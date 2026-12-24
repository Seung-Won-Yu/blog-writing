import contextlib
import copy
import io
import json
import shutil
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path
from unittest import mock

from blog_pipeline.publishing import claude_writer as writer
from blog_pipeline.publishing.editorial_quality import ad_position_ok

REPO = Path(__file__).resolve().parents[1]
DAY = "2026-12-22"


def block(t, **values):
    return {"t": t, "text": "", "items": [], "caption": "", "headers": [], "rows": [], "language": "", "image": "",
            "reusable": False, **values}


def answer(images, title):
    """A complete reply in the shape that the API schema requires."""
    filler = "앞면 숫자는 안에 든 전지의 크기라서 꺼내 쓰는 양과 달라요. 그래서 뒷면을 같이 봐야 합니다."
    return {
        "headline": "보조배터리 정격 용량 읽는 법", "meta_description": "뒷면 숫자로 비교하는 법",
        "opening": "앞면 숫자가 같은 보조배터리 두 개라면 뒷면의 정격 용량이 큰 쪽이 에너지를 더 내보내요.",
        "bridge": "두 모델의 공식 사양을 같은 조건으로 놓고 계산해 봤어요.",
        "story_heading": "앞면은 같은데 뒷면이 달라요", "blurb": "두 제품을 나란히 놓고 보겠습니다.",
        "content": [
            block("p", text="두 모델의 셀 표기는 똑같이 10,000mAh예요. 달라지는 것은 모델 하나뿐입니다."),
            block("h", text="왜 숫자가 줄어들까요"), block("p", text=filler),
            *[block("visual", image=key, caption="뒷면 표기를 함께 보세요.") for key in images],
            block("p", text="일체형은 5V로 27.5Wh를 내보내요. 다른 모델은 같은 조건에서 30Wh입니다."),
            block("h", text="집에 있는 두 대를 견주는 순서"),
            block("ul", items=["두 대를 뒤집어 정격 용량 줄을 찾아요.", "정격 용량에 전압을 곱하고 1,000으로 나눠요."]),
            block("p", text="괄호 안 전압이 같은지 직접 읽어 보세요. 두 값이 Wh로 나왔다면 비교는 끝났어요."),
            block("p", text="숫자가 안 보이면 모델명으로 제조사 사양을 찾아요. 어떤 부품이 차이를 만들었는지는 알 수 없습니다."),
            block("table", caption=title, headers=["보이는 것", "뜻"], rows=[["셀 용량", "안에 든 양"]], reusable=True),
        ],
        "closing": "오늘 가방 속 보조배터리부터 뒤집어 보세요.",
        "quick_summary": ["앞면 숫자가 같아도 내보내는 에너지는 다를 수 있어요."] * 3,
        "quotes": {
            "input": "두 모델의 셀 표기는 똑같이 10,000mAh예요", "variable": "달라지는 것은 모델 하나뿐입니다",
            "before": "일체형은 5V로 27.5Wh를 내보내요", "after": "다른 모델은 같은 조건에서 30Wh입니다",
            "decision": "뒷면의 정격 용량이 큰 쪽이 에너지를 더 내보내요",
            "limits": "어떤 부품이 차이를 만들었는지는 알 수 없습니다", "reader_check": "괄호 안 전압이 같은지 직접 읽어 보세요",
            "step1": "두 대를 뒤집어 정격 용량 줄을 찾아요", "step2": "정격 용량에 전압을 곱하고 1,000으로 나눠요",
            "success": "두 값이 Wh로 나왔다면 비교는 끝났어요", "fallback": "숫자가 안 보이면 모델명으로 제조사 사양을 찾아요",
            "evidence": "일체형은 5V로 27.5Wh를 내보내요",
        },
        "needs": [], "model": "claude-opus-5-6",
    }


def correction(**changes):
    return {"fields": [], "blocks": [], "quotes": [], "quick_summary": [], "needs": [], "model": "claude-opus-5-6", **changes}


def everything(reply):
    """A correction that happens to replace the whole copy."""
    return correction(fields=[{"name": k, "text": reply[k]} for k in [*writer.COPY, "blurb"]],
                      blocks=[{"number": i, "new": reply["content"] if i == 1 else []} for i in range(1, 80)],
                      quotes=[{"name": k, "text": v} for k, v in reply["quotes"].items()], quick_summary=reply["quick_summary"])


class ClaudeWriterTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.source = self.root / f"data/days/{DAY}.json"
        self.proof = self.root / f".local-drafts/life-proof/{DAY}.json"
        self.source.parent.mkdir(parents=True)
        shutil.copy(REPO / f"data/days/{DAY}.json", self.source)
        draft = json.loads(self.source.read_text(encoding="utf-8"))
        draft["generation"].update(provider="codex-agent", model="gpt-6.2-sol")
        writer.save(self.source, draft)
        self.title = "보조배터리 뒷면 1분 판별표"
        writer.save(self.proof, {"draft_id": DAY, "track": "practical", "keyword": "보조배터리 정격 용량",
                                 "deliverable": self.title, "command": f"python3 {Path.home()}/lab.py"})
        self.before = self.source.read_bytes()
        self.good = answer(list(writer.visuals(draft)), self.title)
        # The fixture is far shorter than a real article. Editorial length has its own test.
        editorial = mock.patch.object(writer, "source_authoring_reasons", return_value=[])
        self.editorial = editorial.start()
        self.addCleanup(editorial.stop)

    def replying(self, replies):
        """Stand in for the paid call. A correction gets the reply in the shape that a correction has."""
        left = list(replies)

        def reply(root, draft, user, form, **hooks):
            r = left.pop(0)
            if isinstance(r, Exception):
                raise r
            r = copy.deepcopy(r)
            return everything(r) if "fields" in form["properties"] and "fields" not in r else r

        return mock.patch.object(writer, "request", side_effect=reply)

    def run_writer(self, *args, replies=()):
        out = io.StringIO()
        with self.replying(replies) as request, \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = writer.main([*args, "--root", str(self.root)])
        return code, out.getvalue(), request

    def test_applied_copy_keeps_facts_and_images_and_can_be_restored(self):
        code, output, _ = self.run_writer("run", DAY, replies=[self.good])
        self.assertEqual(code, 0, output)
        old, new = json.loads(self.before), writer.read(self.source)
        self.assertEqual(new["generation"]["provider"], "claude-api")
        self.assertEqual(new["images"], old["images"])
        self.assertEqual(new["news"][0]["references"], old["news"][0]["references"])
        self.assertEqual(writer.visuals(new), writer.visuals(old))
        self.assertEqual(sum(b["t"] == "ad_break" for b in new["news"][0]["content"]), 1)
        self.assertEqual(writer.read(self.proof)["after"], self.good["quotes"]["after"])
        new["images"]["cover"]["alt"] = "나중에 바꾼 설명"
        writer.save(self.source, new)
        self.assertEqual(self.run_writer("restore", DAY)[0], 0)
        restored = writer.read(self.source)
        self.assertEqual(restored["editorial"], old["editorial"])
        self.assertEqual(restored["generation"], old["generation"])
        self.assertEqual(restored["images"]["cover"]["alt"], "나중에 바꾼 설명")

    def test_reasons_go_back_once_and_the_draft_survives_a_second_failure(self):
        bad = copy.deepcopy(self.good)
        bad["quotes"]["after"] = "본문에 없는 문장입니다"
        code, _, request = self.run_writer("run", DAY, replies=[bad, self.good])
        self.assertEqual(code, 0)
        self.assertIn("after", request.call_args_list[1].args[2])
        self.assertEqual(self.run_writer("restore", DAY)[0], 0)
        before = self.source.read_bytes()
        code, output, request = self.run_writer("run", DAY, replies=[bad, bad])
        self.assertEqual((code, request.call_count), (5, 2))
        self.assertIn("COPY_REJECTED", output)
        self.assertEqual(self.source.read_bytes(), before)

    def run_strict(self, *replies):
        with self.replying(replies) as request, contextlib.redirect_stdout(io.StringIO()):
            try:
                writer.run(self.root, DAY, strict=True)
                return None, request
            except writer.WriterError as error:
                return error, request

    def test_a_length_problem_names_the_place_and_the_size(self):
        self.editorial.return_value = ["quality_editorial"]
        found = " ".join(writer.problems(DAY, writer.read(self.source), writer.read(self.proof), self.good, strict=True))
        self.assertIn(f"closing는 공백 포함 100~1000자여야 합니다. 지금 {len(self.good['closing'])}자입니다.", found)
        self.assertNotIn("story_heading", found)
        self.good["quotes"]["after"] = "본문에 없는 문장입니다"  # both problems arrive in one message
        both = " ".join(writer.problems(DAY, writer.read(self.source), writer.read(self.proof), self.good, strict=True))
        self.assertTrue("closing는" in both and "after" in both, both)

    def test_a_long_paragraph_is_split_without_another_paid_call(self):
        quote = "일체형은 5V로 27.5Wh를 내보내요. 다른 모델은 같은 조건에서 30Wh입니다."
        long = "앞면에 적힌 숫자는 안에 든 전지의 크기라서 밖으로 나오는 양과 다릅니다. " * 3 + quote + " 그래서 뒷면을 같이 읽어야 두 대를 견줄 수 있어요." * 2
        blocks = writer.split_long([block("p", text=long), block("h", text="다음")], {"after": quote})
        self.assertEqual(" ".join(b["text"] for b in blocks if b["t"] == "p"), " ".join(long.split()))
        self.assertTrue(all(len(b["text"]) <= writer.PARAGRAPH for b in blocks))
        self.assertTrue(any(quote in b["text"] for b in blocks))
        one = [block("p", text="끝나지 않는 문장 " * 30)]
        self.assertEqual(writer.split_long(one, {}), one)

    def test_a_correction_changes_only_what_it_returns(self):
        self.editorial.side_effect = lambda source, _: ["quality_editorial"] if len(source["editorial"]["closing"]) < 100 else []
        closing = "앞면이 똑같아 고르지 못하던 두 대였습니다. " * 4 + "가방 속 두 대를 뒤집어 정격 용량을 나란히 놓으면 어느 쪽을 챙길지 보여요."
        error, request = self.run_strict(self.good, correction(fields=[{"name": "closing", "text": closing}]))
        self.assertIsNone(error)
        user, form = request.call_args_list[1].args[2:]
        self.assertIn("closing는 공백 포함 100~1000자여야 합니다", user)
        self.assertIn(f"[1] {json.dumps({'t': 'p', 'text': self.good['content'][0]['text']}, ensure_ascii=False)}", user)
        self.assertNotIn("headline", form["properties"])
        kept = writer.read(self.root / writer.OUT / f"{DAY}.json")
        self.assertEqual({**kept, "closing": ""}, {**self.good, "closing": ""})
        self.assertEqual(kept["closing"], closing)

    def test_a_correction_can_replace_split_and_drop_blocks(self):
        one, two, three = (block("p", text=t) for t in ("첫째예요.", "둘째예요.", "셋째예요."))
        old = {**self.good, "content": [one, two, three], "needs": ["전압 확인"]}
        fixed = writer.patched(old, correction(blocks=[{"number": 1, "new": [three, one]}, {"number": 2, "new": []}, {"number": 9, "new": [two]}, {"number": 1, "new": [two]}],
                                               quick_summary=["한 문장만 고쳤어요."],
                                               fields=[{"name": "bridge", "text": " "}], needs=["전압 확인", "출력 확인"]))
        self.assertEqual(fixed["content"], [three, one, two, three, two])  # nothing that was paid for is lost
        self.assertEqual(fixed["quick_summary"], old["quick_summary"])
        self.assertEqual((fixed["bridge"], fixed["quotes"]), (old["bridge"], old["quotes"]))
        self.assertEqual(fixed["needs"], ["전압 확인", "출력 확인"])

    def test_a_quote_with_a_few_other_letters_is_put_back_without_a_paid_call(self):
        self.good["quotes"].update(after="다른 모델은 똑같은 조건에서 30Wh입니다", step2="정격 용량에 전압을 곱해요")
        healed = writer.heal(self.good)["quotes"]
        self.assertEqual(healed["after"], "다른 모델은 같은 조건에서 30Wh입니다.")
        self.assertEqual(healed["step2"], self.good["content"][-4]["items"][1])
        self.good["quotes"]["after"] = "다른 모델은 같은 조건에서 32Wh입니다"  # another number is another claim
        self.assertEqual(writer.heal(self.good)["quotes"]["after"], self.good["quotes"]["after"])
        error, request = self.run_strict(answer(list(writer.visuals(writer.read(self.source))), self.title))
        self.assertEqual((error, request.call_count), (None, 1))

    def test_the_form_states_how_long_each_field_may_be(self):
        fields = writer.schema("practical", {"closing": (100, 1000)})["properties"]
        self.assertIn("100~1000자", fields["closing"]["description"])
        self.assertIn("35~110자", fields["opening"]["description"])

    def test_the_action_is_the_end_of_the_closing_and_is_printed_once(self):
        end = "가방 속 두 대를 뒤집어 정격 용량을 나란히 놓으면 어느 쪽을 챙길지 보여요."
        self.good["closing"] = "앞면이 똑같아 고르지 못하던 두 대였습니다. " + end
        self.assertEqual(self.run_writer("run", DAY, replies=[self.good])[0], 0)
        source = writer.read(self.source)
        self.assertEqual(source["editorial"]["action"], end)
        from blog_pipeline.publishing.export_tistory import build_closing_section
        self.assertEqual(build_closing_section(source["editorial"]).count(end), 1)

    def test_the_cloud_run_gets_three_tries_and_the_next_run_continues_the_same_copy(self):
        bad = copy.deepcopy(self.good)
        bad["quotes"]["after"] = "본문에 없는 문장입니다"
        error, request = self.run_strict(bad, bad, bad)
        self.assertEqual((error.code, request.call_count), (5, 3))
        error, request = self.run_strict(self.good)
        self.assertIsNone(error)
        self.assertIn("지난 원고", request.call_args.args[2])
        self.assertIn("after", request.call_args.args[2])
        self.assertFalse((self.root / writer.OUT / f"{DAY}.rejected.json").exists())

    def test_a_stopped_copy_that_now_passes_costs_nothing(self):
        bad = copy.deepcopy(self.good)
        bad["quotes"]["after"] = "본문에 없는 문장입니다"
        self.run_strict(bad, bad, bad)
        left = self.root / writer.OUT / f"{DAY}.rejected.json"
        writer.save(left, self.good)
        error, request = self.run_strict()
        self.assertEqual((error, request.call_count), (None, 0))
        self.assertEqual(writer.read(self.source)["generation"]["provider"], "claude-api")
        self.assertEqual(self.run_writer("restore", DAY)[0], 0)
        draft = writer.read(self.source)  # other notes mean another article, so nothing is carried over
        draft["editorial"]["audience_problem"] += " 다른 사람"
        writer.save(self.source, draft)
        writer.save(left, bad)
        error, request = self.run_strict(self.good)
        self.assertEqual((error, request.call_count), (None, 1))
        self.assertNotIn("지난 원고", request.call_args.args[2])

    def test_the_writer_is_told_which_stock_phrase_was_rejected(self):
        bad = copy.deepcopy(self.good)
        paragraph = next(b for b in bad["content"] if b["t"] == "p")
        paragraph["text"] = "결론적으로 " + paragraph["text"]
        code, _, request = self.run_writer("run", DAY, replies=[bad, self.good])
        self.assertEqual(code, 0)
        self.assertIn("결론적으로", request.call_args_list[1].args[2])

    def test_voice_names_orders_twins_even_sentences_and_question_headings(self):
        self.assertEqual(writer.voice(self.good), [])
        stiff = copy.deepcopy(self.good)
        stiff["content"] += [block("p", text=f"{name} 칸에 적힌 숫자를 하나씩 읽어 보세요.") for name in ("첫째", "둘째", "셋째", "넷째", "다섯째")]
        stiff["content"].append(block("p", text="정격 용량에 전압을 곱하고 1,000으로 나눠요."))
        stiff["content"] += [block("h", text="왜 다를까요?"), block("h", text="무엇을 볼까요?")]
        notes = " ".join(writer.voice(stiff))
        for word in ("하세요", "같은 말", "질문"):
            self.assertIn(word, notes)
        flat = copy.deepcopy(self.good)
        flat["content"] = [block("p", text=f"{n}번 전지는 {n * 7}칸 옆 자리에 놓여 있어요.") for n in range(10, 40)]
        self.assertIn("문장 길이", " ".join(writer.voice(flat)))
        self.assertIn("'~요'", " ".join(writer.voice(flat)))

    def test_repeated_names_and_values_are_not_twins(self):
        self.good["content"].append(block("table", caption="값", headers=["도구", "값"], rows=[["TypeScript 7 컴파일러", "2026-10-26T00:00:00"]] * 2))
        self.assertEqual(writer.voice(self.good), [])

    def test_tone_gets_one_rewrite_and_never_costs_the_draft(self):
        stiff, broken = copy.deepcopy(self.good), copy.deepcopy(self.good)
        stiff["content"].append(block("p", text="정격 용량에 전압을 곱하고 1,000으로 나눠요."))
        stiff["closing"] = "말투를 고치기 전 원고예요."
        broken["quotes"]["after"] = "본문에 없는 문장입니다"
        for second, closing in ((self.good, self.good["closing"]), (stiff, stiff["closing"]), (broken, stiff["closing"]),
                                (writer.WriterError(4, "API_FAILED"), stiff["closing"])):
            code, output, request = self.run_writer("run", DAY, replies=[stiff, second])
            self.assertEqual((code, request.call_count), (0, 2), output)
            self.assertIn("같은 말", request.call_args_list[1].args[2])
            self.assertEqual(writer.read(self.source)["editorial"]["closing"], closing)
            self.assertEqual(self.run_writer("restore", DAY)[0], 0)

    def test_missing_images_and_long_intro_are_reported_together(self):
        self.good["bridge"] = "가" * 131
        self.good["content"] = [b for b in self.good["content"] if b["t"] != "visual"]
        found = writer.problems(DAY, writer.read(self.source), writer.read(self.proof), self.good)
        self.assertTrue(any("bridge" in item for item in found) and any("그림 키" in item for item in found), found)

    def test_new_editorial_gaps_become_plain_requests(self):
        draft = writer.read(self.source)
        self.editorial.side_effect = lambda source, _: (
            ["quality_tags"] if source == draft else ["quality_tags", "quality_repetition"])
        found = writer.problems(DAY, draft, writer.read(self.proof), self.good)
        self.assertEqual(found, [writer.HINTS["quality_repetition"]])

    def test_a_length_or_layout_gap_is_reported_with_its_size(self):
        source = writer.read(self.source)
        identity = writer.resolve_draft_identity(DAY, source)
        size = writer.depth_policy_for(identity, "")
        p, h = {"t": "p", "text": "가" * 200}, {"t": "h", "text": "소제목입니다"}
        content = source["news"][0]["content"] = [p, p, h, p, p, {"t": "ad_break"}, h, p, p, h, p, h, p, {"t": "ul", "items": ["하나", "둘"]}]
        with mock.patch.object(writer, "depth_policy_for", return_value={**size, "minimum_headings": 4, "maximum_headings": 6, "minimum_blocks": 11,
                                                                         "minimum_minutes": 2, "maximum_minutes": 10, "required_block_types": {"ul"}}):
            self.assertEqual([], writer.depth_gaps(source, identity))
            content += [p] * 30
            over = writer.article_length(source) - 10 * writer.READ_PER_MINUTE
            self.assertIn(f"{over:,}자 넘칩니다", writer.depth_gaps(source, identity)[0])
            del content[7:]
            found = " ".join(writer.depth_gaps(source, identity))
            self.assertTrue("지금 2개" in found and "목록(ul)" in found and "11개" in found, found)

    def test_steps_are_taken_from_one_list(self):
        self.good["content"][-4]["items"].append("두 값을 나란히 적어 큰 쪽을 골라요.")
        self.assertEqual(self.run_writer("run", DAY, replies=[self.good])[0], 0)
        self.assertEqual(len(writer.read(self.source)["editorial"]["reader_path"]["action_steps"]), 3)
        self.good["content"][-4]["items"] = ["두 대를 뒤집어 정격 용량 줄을 찾아요."]
        self.good["content"].insert(-3, block("p", text="정격 용량에 전압을 곱하고 1,000으로 나눠요."))
        found = writer.problems(DAY, writer.read(self.source), writer.read(self.proof), self.good)
        self.assertTrue(any("목록(ul)" in item for item in found), found)

    def test_a_note_needs_an_earlier_claude_copy(self):
        code, _, request = self.run_writer("run", DAY, "--note", "짧게")
        self.assertEqual((code, request.call_count), (2, 0))
        self.run_writer("run", DAY, replies=[self.good])
        code, _, request = self.run_writer("run", DAY, "--note", "맺음말을 짧게", replies=[self.good])
        self.assertEqual(code, 0)
        self.assertIn("맺음말을 짧게", request.call_args.args[2])

    def test_missing_key_changes_nothing(self):
        out = io.StringIO()
        missing = mock.Mock(returncode=44, stdout="")
        with mock.patch.dict(writer.os.environ, {"ANTHROPIC_API_KEY": ""}), \
                mock.patch.object(writer.subprocess, "run", return_value=missing), contextlib.redirect_stderr(out):
            code = writer.main(["run", DAY, "--root", str(self.root)])
        self.assertEqual(code, 3)
        self.assertIn("KEY_MISSING", out.getvalue())
        self.assertEqual(self.source.read_bytes(), self.before)

    def test_paid_calls_are_limited_per_draft(self):
        usage = self.root / writer.USAGE
        usage.parent.mkdir(parents=True, exist_ok=True)
        usage.write_text("header\n" + f"now,{DAY},m,1,1,0.1,end_turn\n" * writer.MAX_CALLS, encoding="utf-8")
        with mock.patch.object(writer, "client") as client, self.assertRaises(writer.WriterError) as caught:
            writer.request(self.root, DAY, "x", writer.schema("practical"))
        self.assertIn("CALL_LIMIT", str(caught.exception))
        client.assert_not_called()

    @unittest.skipUnless(find_spec("anthropic"), "The publishing job runs without the Claude SDK.")
    def test_broken_answers_are_paid_for_and_reported(self):
        import anthropic
        half = mock.Mock(model="m", stop_reason=None, usage=mock.Mock(input_tokens=1000, output_tokens=0, cache_read_input_tokens=0,
                                                                     cache_creation_input_tokens=0, server_tool_use=None, iterations=None))
        (self.root / writer.STYLE).parent.mkdir(parents=True, exist_ok=True)
        (self.root / writer.STYLE).write_text("글투", encoding="utf-8")
        api, guard, paid = mock.MagicMock(), mock.Mock(), mock.Mock()
        stream = api.beta.messages.stream.return_value.__enter__.return_value
        stream.get_final_message.side_effect = anthropic.APIConnectionError(request=mock.Mock())
        stream.current_message_snapshot = half
        with mock.patch.object(writer, "client", return_value=api), mock.patch.object(writer.time, "sleep") as pause, \
                contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(writer.Dropped) as caught:
                writer.request(self.root, DAY, "x", writer.schema("practical"), guard, paid)
            self.assertIn("API_ERROR", str(caught.exception))
            pause.assert_called_once()  # one repeat, and the budget is asked before it
            self.assertEqual(2, guard.call_count)
            self.assertAlmostEqual(0.004, paid.call_args.args[0])
            self.assertEqual(2, writer.calls(self.root, DAY))
            # A refusal such as an empty balance would only fail again.
            account = "0a1b2c3d-1111-2222-3333-444455556666"
            stream.get_final_message.side_effect = anthropic.BadRequestError(
                f"Your credit balance is too low {account}", response=mock.Mock(status_code=400), body=None)
            with self.assertRaises(writer.WriterError) as caught:
                writer.request(self.root, DAY, "x", writer.schema("practical"), guard, paid)
        self.assertNotIsInstance(caught.exception, writer.Dropped)
        self.assertNotIn(account, str(caught.exception))
        self.assertEqual(3, guard.call_count)

    def test_pack_hides_the_local_account_and_names_the_take_away(self):
        text = writer.pack(self.root, DAY).read_text(encoding="utf-8")
        self.assertNotIn(str(Path.home()), text)
        self.assertIn(self.title, text)

    def test_pack_numbers_the_sources_and_dates_the_checked_facts(self):
        source, proof = writer.read(self.source), writer.read(self.proof)
        first, *others = source["news"][0]["references"]
        self.assertNotIn("확인한 사실", writer.pack(self.root, DAY).read_text(encoding="utf-8"))  # a draft without a fact list
        proof.update(facts=[{"text": "값은 4KB이다", "url": first["url"]}], source_dates={first["url"]: "2026-03-26"}, fallback="묶어서 옮긴다")
        writer.save(self.proof, proof)
        text = writer.pack(self.root, DAY).read_text(encoding="utf-8")
        self.assertIn("페이지 날짜 2026-03-26", text)
        self.assertEqual(len(others), text.count("페이지에 날짜 없음"))
        self.assertIn("- 값은 4KB이다 (1)", text)
        self.assertIn("- 안 될 때의 대안: 묶어서 옮긴다", text)

    def test_story_first_layout_applies_only_to_claude_copy(self):
        self.assertTrue(ad_position_ok({"generation": {"provider": "claude-api"}}, 0.52))
        self.assertFalse(ad_position_ok({"generation": {"provider": "claude-api"}}, 0.7))
        self.assertFalse(ad_position_ok({"generation": {"provider": "codex-agent"}}, 0.52))


if __name__ == "__main__":
    unittest.main()
