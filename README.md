# 하루의 생활연구소 · 글감 찾기부터 발행 준비까지

<a href="https://won0322.tistory.com/242"><img align="right" width="34%" src="design/haru/wifi-cover.webp" alt="공유기 위에 잠든 고양이와 빠진 인터넷 케이블"></a>

**AI가 쓴 초안에, 열어 본 적 없는 페이지의 숫자가 들어 있다면?**

이 프로젝트는 티스토리 블로그 [하루의 생활연구소](https://won0322.tistory.com/)의 글을 준비합니다. Claude가 조사하고 쓰고, OpenAI가 그림을 그립니다. 그 사이마다 코드가 실제로 연 페이지인지, 숫자가 실행 결과에 있는지, 이미 쓴 글과 겹치는지 대조합니다. 어긋난 곳은 다시 쓰게 하고, 끝내 통과하지 못하면 멈춥니다. 블로그에 올릴지는 사람이 읽고 정합니다.

개인 프로젝트 · 2026년 7월부터<br>
Python · GitHub Actions · Claude API · OpenAI Images · JavaScript · CSS

[운영 중인 블로그](https://won0322.tistory.com/) · [발행 도우미](https://seung-won-yu.github.io/blog-writing/) · [포트폴리오](https://seung-won-yu.github.io/portfolio/cases/blog/)

<br clear="right">

## 글 한 편이 만들어지는 순서

2026년 12월 25일부터 월요일에서 금요일까지의 글을 GitHub Actions가 이 순서로 준비합니다.

| 단계 | 하는 일 | 코드와 기준 |
| --- | --- | --- |
| 1. 글감 | 구글 자동완성에서 오늘의 후보를 모읍니다. 전화번호나 업체처럼 설명으로 답할 수 없는 말과 이미 쓴 글은 뺍니다. | [자동완성 수집](blog_pipeline/collection/google_discovery.py) |
| 2. 조사 | Claude가 하나를 골라 자료를 읽습니다. 코드가 출처와 측정값을 대조하고 어긋난 칸만 다시 받습니다. | [조사 기준](agent/CLOUD_RESEARCH.md) · [대조](blog_pipeline/publishing/cloud_draft.py) |
| 3. 본문 | 답에서 시작해 한 상황으로 끝까지 이어 씁니다. 규칙에 걸리면 고칠 문단만 다시 받습니다. | [글쓰기 기준](agent/CLAUDE_STYLE.md) · [집필](blog_pipeline/publishing/claude_writer.py) |
| 4. 사실 검토 | 완성된 글을 조사 자료와 다시 맞춰 봅니다. 자료만으로 판단하지 못한 곳은 사람이 볼 메모로 남깁니다. | [검토 기준](agent/CLOUD_REVIEW.md) |
| 5. 그림 | OpenAI가 그리고 Claude가 한 장씩 확인합니다. 숫자를 비교하는 도표는 코드가 그립니다. | [그림 제작](blog_pipeline/publishing/cloud_images.py) |
| 6. 배포 | 전체 시험과 그림 검사를 통과하면 발행 도우미에 올립니다. | [배포 작업](.github/workflows/publish-drafts.yml) |
| 7. 게시 | 사람이 도우미에서 글과 메모를 읽고 티스토리에 직접 올립니다. | [발행 도우미](https://seung-won-yu.github.io/blog-writing/) |

중간에 멈춰도 조사 결과와 그림은 남아서 다음 실행이 이어받습니다. 한 편에 쓸 수 있는 금액에도 상한이 있습니다. 실행 시각과 멈췄을 때 보는 법은 [GitHub 제작 안내](agent/CLOUD_DRAFT.md)에 있습니다.

## 직접 돌려 보기

Python 3.12 이상이면 저장소 루트에서 바로 됩니다. 계정, API 키, 추가 설치가 필요 없습니다.

```bash
python3 -m unittest tests.test_claude_writer
```

원고가 규칙에 걸렸을 때 무엇을 돌려보내고 무엇을 코드가 고치는지 확인하는 시험입니다.

```bash
python3 -m examples.editorial_handoff
```

수집이 실패했는데 지난 파일이 남아 있는 날을 재현합니다. 파일이 있다는 이유로 진행하지 않고 `RECOLLECT_REQUIRED`를 냅니다. [예제 코드](examples/editorial_handoff.py)는 실제 검사 함수를 그대로 부릅니다.

## 읽는 화면도 직접 만들었습니다

[와이파이 연결 문제 글](https://won0322.tistory.com/242)에서 **글 순서**를 펼치면 필요한 문단으로 바로 갈 수 있습니다. 용어를 누르면 풀이가 나오고, 따라 할 순서는 하나씩 체크할 수 있습니다. 저장한 글은 같은 브라우저의 홈에서 다시 열립니다.

[스킨 구성과 만든 이유](design/haru/) · [글에 나온 실험을 해 보는 자료실](https://seung-won-yu.github.io/blog-writing/lab/)

## 폴더 안내

| 위치 | 내용 |
| --- | --- |
| [blog_pipeline/](blog_pipeline) | 수집, 조사 대조, 집필, 그림, 티스토리용 HTML, 검사 |
| [agent/](agent) | AI에게 주는 지시문과 제작 기준 |
| [config/](config) | 글감 씨앗말, 출처, 공개 글 목록 |
| [data/published/](data/published) | 지금 공개된 글의 본문. 글을 고칠 때 기준으로 씁니다 |
| [data/days/](data/days) | 제작한 원고 |
| [design/](design) | 블로그 스킨 소스 |
| [docs/](docs) | 발행 도우미와 실험 자료실(GitHub Pages) |
| [tests/](tests) | 회귀 시험 |

설치와 화면 검수, 성과 점검은 [운영 안내](OPERATIONS.md)를 봅니다. 그동안 무엇을 왜 바꿨는지는 [개선 기록](CHANGELOG.md)에 있습니다.

## 공개하지 않는 것

검색 통계 원본, API 키, 로그인 정보는 저장소에 넣지 않습니다. 통계가 섞여 들어오면 [시험이 막습니다](tests/test_import_search_demand.py).

## 이용 안내

개인 프로젝트의 구현과 검증 과정을 공개합니다. 별도의 오픈소스 라이선스를 부여하지 않으며 코드와 콘텐츠의 재사용·재배포에는 작성자의 허락이 필요합니다.
