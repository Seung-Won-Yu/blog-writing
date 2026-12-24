# 운영 안내

[프로젝트 소개](README.md) · [GitHub 제작 안내](agent/CLOUD_DRAFT.md) · [화면 검수](agent/BROWSER_QA.md) · [개선 기록](CHANGELOG.md)

블로그를 운영하는 사람이 보는 문서입니다. 지금 켜져 있는 작업, 글이 나온 뒤 할 일, 점검 명령을 모았습니다.

## 지금 도는 작업

| 언제(한국 시각) | 작업 | 하는 일 |
| --- | --- | --- |
| 월~금 00:17, 04:47 | [write-drafts.yml](.github/workflows/write-drafts.yml) | 글감 선정, 조사, 본문, 사실 검토, 그림. 통과하면 `main`에 저장 |
| `main`이 바뀔 때 | [publish-drafts.yml](.github/workflows/publish-drafts.yml) | 전체 시험을 돌리고 [발행 도우미](https://seung-won-yu.github.io/blog-writing/) 배포 |

GitHub 예약은 몇 시간씩 늦게 시작될 때가 있어 전날 18:17과 21:17에도 같은 작업을 걸어 둡니다. 자정 전에 시작된 실행은 비용 없이 끝납니다. 컴퓨터를 켜 둘 필요는 없습니다.

월·수·금 글은 2026년 12월 25일부터 같은 작업이 만듭니다. 요일마다 어떤 글을 쓰는지는 [제작 안내](agent/CLOUD_DRAFT.md#요일마다-쓰는-글)에 있습니다. 매일 올릴 필요는 없고, 읽어 보고 괜찮은 글만 게시하면 됩니다.

## 글이 나온 뒤 할 일

1. 발행 도우미에서 오늘 글을 엽니다.
2. "올리기 전에 볼 곳"의 메모를 먼저 확인합니다. 자료만으로 판단하지 못한 내용입니다.
3. 제목, 본문, 그림을 읽고 티스토리에 직접 올립니다. 자동으로 게시되지 않습니다.
4. 티스토리에서 저장한 뒤 공개 화면을 한 번 봅니다. 본문 광고가 빠지거나 새 그림이 회색 칸으로 바뀌는 일이 있습니다.

도우미에는 최근 2주 글만 있습니다. 더 오래된 글은 티스토리에서 이미 고쳤을 수 있어 새 글이 완성될 때마다 화면 파일을 뺍니다. 원고와 그림은 남아 있어 아래 명령으로 다시 꺼낼 수 있습니다. 날짜 자리에 꺼낼 글의 날짜를 넣습니다.

```bash
sh scripts/blog-env python3 -m blog_pipeline.publishing.export_tistory --draft-id 2026-11-30
sh scripts/blog-env python3 -m blog_pipeline.publishing.build_copy_page
```

글이 없으면 [실행 화면](https://github.com/Seung-Won-Yu/blog-writing/actions/workflows/write-drafts.yml)의 요약에서 `멈춘 이유`와 할 일을 봅니다. 이어서 만들려면 `Run workflow`에서 `mode`를 `run`, `again`을 `continue`로 고릅니다. 오류 이름별 뜻은 [멈췄을 때](agent/CLOUD_DRAFT.md#멈췄을-때)에 있습니다.

## 내 컴퓨터에서 준비하기

Git과 Python 명령은 저장소 루트에서 `sh scripts/blog-env …`로 실행합니다. 저장소 전용 `.venv`를 먼저 쓰고 시스템 설정은 바꾸지 않습니다.

```bash
python3 -m venv .venv
.venv/bin/python3 -m pip install -r requirements-images.txt -r requirements-writer.txt
```

화면 검수까지 하려면 로그인 없는 전용 브라우저를 한 번 설치합니다.

```bash
sh scripts/blog-env python3 -m pip install -r requirements-browser.txt
sh scripts/blog-env python3 -m playwright install chromium --only-shell
```

새벽 글은 GitHub에 넣어 둔 키로 돌기 때문에 이 컴퓨터에는 키가 없어도 됩니다. 여기서 직접 돌려 볼 때만 Claude 키를 자기 터미널에서 macOS 키체인에 넣습니다. 입력한 값은 화면에 보이지 않습니다. 둘째 줄은 키가 맞는지 무료로 확인합니다.

```bash
security add-generic-password -U -a "$USER" -s blog-writing-claude -w
sh scripts/blog-env python3 -m blog_pipeline.publishing.claude_writer key-check
```

## 자주 쓰는 명령

오늘 후보 검색어를 무료로 봅니다.

```bash
sh scripts/blog-env python3 -m blog_pipeline.publishing.cloud_draft plan
```

원고를 고친 뒤에는 내보내기, 도우미 갱신, 검사를 차례로 돌립니다. 이 검사에서 걸리면 배포도 멈춥니다.

```bash
sh scripts/blog-env python3 -m blog_pipeline.publishing.export_tistory --draft-id 2026-12-23
sh scripts/blog-env python3 -m blog_pipeline.publishing.build_copy_page
sh scripts/blog-env python3 -m blog_pipeline.publishing.daily_guard --all-publish-ready
sh scripts/blog-env python3 -m blog_pipeline.publishing.optimize_images --check-all
sh scripts/blog-env python3 -m unittest discover -s tests
```

PC와 휴대폰 화면을 캡처해 표, 코드, 그림이 잘리지 않는지 봅니다. `CAPTURED`는 캡처했다는 뜻이고 통과 판정이 아닙니다.

```bash
sh scripts/blog-env python3 -m blog_pipeline.publishing.browser_qa --draft-id 2026-12-23
sh scripts/blog-env python3 -m blog_pipeline.publishing.browser_qa --draft-id 2026-12-23 --published
```

검수 도구 자체가 제대로 잡아내는지는 다음 명령으로 확인합니다.

```bash
BLOG_BROWSER_QA_LIVE=1 sh scripts/blog-env python3 -m unittest tests.test_browser_qa_live
```

원고 하나만 로컬 주소로 열어 보려면 미리보기 서버를 씁니다.

```bash
sh scripts/blog-env python3 -m blog_pipeline.publishing.preview_server --draft-id 2026-12-23
```

## 공개된 글을 고칠 때

- 기준은 [data/published/](data/published)입니다. `data/days/`는 처음 발행하려던 원고라 지금 공개된 글과 다를 수 있습니다.
- 글 주소와 광고 자리는 그대로 두고 본문만 바꿉니다.
- 고친 뒤 저장해 둔 공개 HTML 폴더로 기준본을 갱신합니다. 이 명령은 블로그를 열지 않습니다.

```bash
sh scripts/blog-env python3 -m blog_pipeline.collection.save_published_posts 저장한-폴더
```

- 삭제한 글은 [tistory_removed_posts.json](config/tistory_removed_posts.json)에 적습니다. 자동 글이 같은 주제를 다시 고르지 않습니다.
- 공개 화면을 한꺼번에 많이 열면 티스토리가 접속을 막습니다. 점검은 저장한 HTML로 하고 공개 화면은 꼭 필요한 것만 엽니다.

## 성과를 볼 때

하루 유입보다 최근 28일과 그 전 28일을 같은 길이로 비교합니다.

| 보이는 모습 | 먼저 볼 것 |
| --- | --- |
| 노출은 느는데 클릭이 없음 | 제목 |
| 클릭은 있는데 다른 글로 안 넘어감 | 첫머리와 글 안의 링크 |
| 노출이나 클릭이 30% 이상 줄어듦 | 새 글을 더하기 전에 그 글의 사실, 예제, 링크 |
| 광고 단가만 떨어짐 | 광고를 늘리지 않고 2주 이상 추세 |

Search Console에서 `검색어 × 페이지`로 두 기간을 받은 뒤 [예시 파일](config/search_performance.example.csv)의 열 이름에 맞추면 고칠 글 순서를 만들 수 있습니다. 결과는 git에서 제외된 `.local-drafts/`에 저장됩니다. 결과의 분류는 구글 순위 공식이 아니라 내부 기준입니다. 통계 원본은 저장소에 넣지 않습니다.

```bash
sh scripts/blog-env python3 -m blog_pipeline.collection.analyze_search_performance --input 받은-파일.csv
```

애드센스 신청 전에 볼 항목은 [애드센스 점검 기준](agent/ADSENSE_REVIEW.md)에 있습니다.

## 데이터 원칙

- 로그인 정보, API 키, 검색 통계 원본은 저장소에 넣지 않습니다. 키는 GitHub Secrets나 macOS 키체인에만 둡니다.
- `.local-drafts/`는 git에서 제외된 개인 작업 폴더입니다. 통계, 실행 기록, 스킨 전체 파일을 여기에 둡니다.
- 외부 제목과 링크는 믿을 수 없는 입력으로 다루고 HTML로 바꿀 때 이스케이프합니다.
