# 클로드 본문 쓰기

2026-12-24부터 평일 신규 글은 코덱스가 조사·실험·사실 초안·그림을 맡고, 독자가 읽는 문장은 클로드 API가 쓴다. 사용자가 검토한 뒤 티스토리에 직접 올린다. 이 문서는 말투와 문장 교정에 관한 다른 지침보다 우선한다. 출처·검증·그림·배포 기준은 그대로다.

## 순서

1. 코덱스가 지금까지처럼 정식 원고와 LAB_MONTH 검증 기록을 저장하고 `life_followup --check-source`를 통과시킨다. 이 원고는 사실 초안이다. 말투를 다듬는 데 시간을 쓰지 않는다. 숫자, 조건, 출처, 한계, 그림에 담을 내용을 빠짐없이 정확하게 적는다.
2. 이미지를 만들기 전에 실행한다. ID는 실제 원고 ID(금요일은 `YYYY-MM-DD-automation`)다. 유료 호출이며 사용자가 승인했다. 보통 몇 분 걸린다.

   ```bash
   sh scripts/blog-env python3 -m blog_pipeline.publishing.claude_writer run ID
   ```

3. `APPLIED`가 나오면 같은 `--check-source`와 source-only 가드를 다시 통과시키고 이미지 단계로 간다. 이후 절차는 그대로다.
4. 바뀐 본문의 숫자·조건·메뉴 이름을 출처와 다시 대조한다. `확인할 것`으로 나온 항목은 자료로 확인하고, 확인하지 못한 것은 최종 보고에 적는다.

## 고칠 때

- 코덱스는 클로드가 쓴 문장을 직접 고치지 않는다. 사실 오류나 검사 실패는 무엇이 왜 틀렸는지 적어 다시 맡긴다. 사용자가 준 의견도 같은 방법으로 반영한다. 클로드는 의견과 관련된 칸과 문단만 다시 쓰고 나머지는 그대로 둔다. 원고 하나에 유료 호출은 모두 6번까지다.

   ```bash
   sh scripts/blog-env python3 -m blog_pipeline.publishing.claude_writer run ID --note "고칠 점"
   ```

- `edit_notes`는 참고만 한다. 말투 권고만으로 다시 쓰지 않는다.
- 그림 파일, 출처 링크, 관련 글처럼 문장이 아닌 칸은 코덱스가 고친다.

## 실패했을 때

글쓰기 실패로 그날 제작을 멈추지 않는다. 도구가 `KEY_MISSING`, `API_ERROR`, `NO_COPY`, `COPY_REJECTED`를 내면 원고는 바뀌지 않은 상태다. 한 번 더 실행해도 같으면 코덱스 초안을 LAB_MONTH 필자 말투로 다듬어 기존 절차대로 완성하고, 실행 기록(`.local-drafts/실행일.run.json`)의 `claude_writer`에 오류 코드를 적고 최종 보고 첫 줄에 `클로드 글쓰기 실패`와 그 코드를 쓴다. 이 기록이 없으면 `run_exit_check`가 실행을 끝내지 못하게 한다. 실행하지 않았거나 시간이 부족한 것은 실패 코드로 적지 않는다. 적용한 뒤 검사를 통과시킬 수 없으면 `claude_writer restore ID`로 코덱스 초안을 되돌리고 `COPY_REJECTED`로 적는다.

보안 검토가 이 명령을 거절하면 우회하지 않고 `claude_writer`에 `DENIED`를 적는다. 같은 방법으로 코덱스 초안을 완성하고, 사용자가 직접 실행할 명령 한 줄을 보고에 남긴다.

## 키와 기록

- 키는 사용자가 자기 터미널에서 아래 명령으로 macOS 키체인에 직접 넣는다. 입력한 값은 화면에 보이지 않는다. 바꿀 때도 같은 명령을 쓴다. 코덱스는 이 명령을 대신 실행하지 않으며, 키를 조회·출력·복사하거나 사용자에게 묻지 않는다. 키는 도구만 읽는다.

   ```bash
   security add-generic-password -U -a "$USER" -s blog-writing-claude -w
   ```

- 상태 확인(무료): `sh scripts/blog-env python3 -m blog_pipeline.publishing.claude_writer key-check`
- 자료 묶음, 클로드 원고, 호출 비용은 Git에서 제외된 `.local-drafts/claude-writer/`에만 남는다.
- 클로드가 쓴 원고는 `generation.provider`가 `claude-api`다. 도구가 기록하므로 손으로 바꾸지 않는다. 실험 비교(2026-12-17~2027-01-13)에서는 이 값으로 필자를 나누어 본다.
