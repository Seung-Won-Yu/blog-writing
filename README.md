# 하루의 생활연구소

<a href="https://won0322.tistory.com/"><img src="docs/tistory/assets/readme/home.webp" alt="블로그 첫 화면. 와이파이는 세 칸인데 왜 인터넷이 안 될까라는 질문 옆에 고양이가 공유기를 베고 잠들어 있다"></a>

생활 속 IT 질문에 답하는 티스토리 블로그와, 그 글을 준비하는 자동화입니다. GitHub Actions가 평일 새벽에 글감 조사부터 그림까지 끝내 두면 아침에 제가 읽고 고쳐서 올립니다.

개인 프로젝트 · 기획, 개발, 운영 · 2026년 6월부터<br>
Python · GitHub Actions · Claude API · OpenAI Images · JavaScript · CSS

[블로그](https://won0322.tistory.com/) · [실험 자료실](https://seung-won-yu.github.io/blog-writing/lab/) · [코드](https://github.com/Seung-Won-Yu/blog-writing/tree/b520ed8) · [포트폴리오](https://seung-won-yu.github.io/portfolio/cases/blog/)

## 풀고 싶었던 문제

AI에게 글을 맡기면 그럴듯한 초안은 금방 나옵니다. 그런데 열어 본 적 없는 페이지가 출처로 붙거나 실행한 적 없는 숫자가 결과처럼 적혀 있어도, 읽어서는 알아차리기 어렵습니다. 그렇다고 한 줄씩 손으로 확인하면 직접 쓰는 것만큼 시간이 듭니다.

그래서 기록으로 확인할 수 있는 것은 코드가 대조하고, 사람은 판단이 필요한 곳만 보도록 나눴습니다.

## 글 한 편이 나오기까지

| 단계 | 맡은 쪽 | 통과하지 못하면 |
| --- | --- | --- |
| 글감 | 코드가 구글 자동완성에서 후보를 모으고, 이미 쓴 글과 겹치는 말을 뺍니다 | 쓸 만한 후보가 없으면 그날은 쉽니다 |
| 조사 | Claude Sonnet이 자료를 열어 읽습니다 | 열지 않은 출처나 실행 결과에 없는 숫자가 있는 칸만 다시 받습니다 |
| 글쓰기 | Claude Opus가 답에서 시작해 한 상황으로 이어 씁니다 | 규칙에 걸린 문단만 다시 받습니다 |
| 사실 검토 | Claude Opus가 완성된 글을 조사 자료와 다시 맞춰 봅니다 | 한 번 고치고, 판단하지 못한 곳은 사람이 볼 메모로 남깁니다 |
| 그림 | OpenAI가 그리고 Claude가 한 장씩 봅니다. 숫자를 비교하는 도표는 코드가 그립니다 | 글자가 틀리거나 내용과 다른 그림만 다시 그립니다 |
| 배포 | GitHub Actions가 자동 시험과 원고 검사를 돌립니다 | 하나라도 어긋나면 올리지 않습니다 |
| 게시 | 사람이 읽고 티스토리에 올립니다 | 마음에 들지 않으면 올리지 않습니다 |

## 만들면서 정한 것

### 출처는 모델에게 되묻지 않고 실행 기록에서 찾습니다

Claude가 페이지를 열고 코드를 돌리면 그 기록이 응답에 함께 남습니다. 여기서 실제로 연 주소와 출력만 따로 모아 두고, 조사 자료에 적힌 출처와 숫자를 맞춰 봅니다. 연 적 없는 주소가 하나라도 있으면 다음 단계로 넘어가지 못합니다.

[기록 모으기](https://github.com/Seung-Won-Yu/blog-writing/blob/b520ed8/blog_pipeline/publishing/cloud_draft.py#L284-L298) · [출처와 숫자 대조](https://github.com/Seung-Won-Yu/blog-writing/blob/b520ed8/blog_pipeline/publishing/cloud_draft.py#L360-L455)

### 틀린 곳만 다시 받습니다

처음에는 검사에 걸리면 글을 통째로 다시 쓰게 했습니다. 멀쩡하던 문단까지 바뀌고, 다시 쓸 때마다 비용이 들었습니다. 지금은 어느 칸이 왜 걸렸는지 짚어서 그 부분만 다시 받습니다. 긴 문단 나누기처럼 답이 정해진 일은 모델을 부르지 않고 코드가 고칩니다.

중간에 멈춰도 조사 자료와 그려 둔 그림이 남아 다음 실행이 이어받습니다. 한 편에 쓸 수 있는 금액을 정해 두고, 유료 요청을 보내기 전마다 확인합니다.

[다시 받을 칸 고르기](https://github.com/Seung-Won-Yu/blog-writing/blob/b520ed8/blog_pipeline/publishing/cloud_draft.py#L491-L504) · [비용 상한](https://github.com/Seung-Won-Yu/blog-writing/blob/b520ed8/blog_pipeline/publishing/cloud_draft.py#L118-L121)

### 조사는 가벼운 모델에, 글은 좋은 모델에 맡깁니다

조사 결과는 코드와 다음 모델이 두 번 더 확인하므로 단가가 절반인 Sonnet으로 낮췄습니다. 문장의 질과 사실 판단이 바로 드러나는 글쓰기와 검토는 Opus에 두었습니다. Sonnet이 끝내지 못한 조사는 Opus가 이어받습니다.

### 게시 버튼은 사람이 누릅니다

티스토리에 자동으로 올리는 기능은 넣지 않았습니다. 자료만으로 판단하지 못한 내용은 "올리기 전에 볼 곳"에 모이고, 저는 그 메모부터 읽습니다. 올리기 전 원고는 로그인해야 볼 수 있습니다.

### 글을 늘리는 대신 줄였습니다

이 프로젝트는 AI 뉴스를 매일 요약하는 사이트로 시작했습니다. 며칠만 지나도 다시 찾을 이유가 없는 글이 쌓여서, 8월부터 시간이 지나도 찾아볼 질문으로 방향을 바꿨습니다. 12월에는 짧은 요약과 겹치는 글 31편을 지우고 12편을 5편으로 합쳤습니다. 인사말과 요약 상자로 시작하던 글은 답부터 말하고 이유를 이어 설명하도록 다시 썼습니다.

## 읽는 화면

<img src="docs/tistory/assets/readme/post.webp" width="32%" alt="휴대폰 글 화면. 질문 제목 아래에 답 문장이 형광펜으로 표시돼 있다"> <img src="docs/tistory/assets/readme/post-order.webp" width="32%" alt="같은 글에서 글 순서를 펼쳐 소제목 다섯 개가 보이는 화면">

티스토리 스킨도 직접 만들었습니다. 질문과 답 한 줄이 먼저 보이고, 긴 글은 "글 순서"에서 필요한 문단으로 바로 갑니다. 용어 풀이, 따라 할 순서 체크, 저장한 글 다시 열기는 회원가입 없이 됩니다.

예전 글 72편쯤은 목록에서 본 그림과 글을 열었을 때 나오는 그림이 서로 달랐습니다. 글을 하나씩 다시 올리는 대신 스킨 스크립트 한 곳에서 맞췄습니다.

[와이파이 글에서 보기](https://won0322.tistory.com/242) · [스킨 소스와 만든 이유](https://github.com/Seung-Won-Yu/blog-writing/tree/b520ed8/design/haru)

## 지금 상태

2026년 12월 24일 기준입니다.

- 공개 글은 102편입니다.
- 배포할 때마다 자동 시험 574개를 돌립니다. 브라우저나 Claude SDK가 필요한 8개는 이때 건너뜁니다.
- GitHub가 처음부터 끝까지 준비한 첫 글은 12월 24일에 나왔고, 25일부터 월요일에서 금요일까지로 넓힙니다.
- 글을 고친 뒤 검색 유입이 얼마나 달라졌는지는 아직 확인하지 못했습니다.

## 코드 보기

운영 중인 코드와 원고는 12월에 비공개 저장소로 옮겼습니다. 옮기기 직전 코드는 이 저장소의 [b520ed8](https://github.com/Seung-Won-Yu/blog-writing/tree/b520ed8)에서 볼 수 있습니다.

| 볼 곳 | 내용 |
| --- | --- |
| [cloud_draft.py](https://github.com/Seung-Won-Yu/blog-writing/blob/b520ed8/blog_pipeline/publishing/cloud_draft.py) | 조사, 대조, 이어하기, 비용 상한 |
| [claude_writer.py](https://github.com/Seung-Won-Yu/blog-writing/blob/b520ed8/blog_pipeline/publishing/claude_writer.py) | 글쓰기 요청과 문단 단위 수정 |
| [cloud_images.py](https://github.com/Seung-Won-Yu/blog-writing/blob/b520ed8/blog_pipeline/publishing/cloud_images.py) | 그림 요청, 한 장씩 확인, 도표 |
| [CLAUDE_STYLE.md](https://github.com/Seung-Won-Yu/blog-writing/blob/b520ed8/agent/CLAUDE_STYLE.md) | Claude에게 주는 글쓰기 기준 |
| [write-drafts.yml](https://github.com/Seung-Won-Yu/blog-writing/blob/b520ed8/.github/workflows/write-drafts.yml) | 새벽 예약과 이어하기 |

Python 3.12 이상이면 계정이나 API 키 없이 시험을 돌려 볼 수 있습니다. 원고가 규칙에 걸렸을 때 무엇을 돌려보내고 무엇을 코드가 고치는지 확인하는 시험입니다.

```bash
git clone https://github.com/Seung-Won-Yu/blog-writing.git
cd blog-writing
git checkout b520ed8
python3 -m unittest tests.test_claude_writer
```

## 이 저장소에 있는 파일

블로그 글이 불러오는 그림과 예제를 두는 곳입니다. `docs`는 비공개 저장소에서 자동으로 올립니다.

| 위치 | 내용 |
| --- | --- |
| [docs/lab](docs/lab) | [글에 나온 실험을 직접 해 보는 자료실](https://seung-won-yu.github.io/blog-writing/lab/) |
| [docs/examples](docs/examples) | 글에서 내려받는 예제 파일 |
| [docs/tistory/assets](docs/tistory/assets) | 글에 들어간 그림. 주소가 바뀌면 공개된 글의 그림이 깨집니다 |

별도의 오픈소스 라이선스를 부여하지 않으며, 코드와 콘텐츠의 재사용·재배포에는 작성자의 허락이 필요합니다.
