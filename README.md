# 하루의 생활연구소 · 콘텐츠 제작과 검수 자동화

<a href="https://won0322.tistory.com/242"><img align="right" width="34%" src="design/haru/wifi-cover.webp" alt="공유기 위에 잠든 고양이와 빠진 인터넷 케이블"></a>

**수요일 아침, 글감 수집이 실패했는데 월요일 파일은 그대로 남아 있다면?**

이 프로젝트는 파일이 있다는 이유만으로 새 초안을 만들지 않습니다. 수집 상태와 후보의 날짜를 대조하고, 원고가 준비되면 휴대폰에서 표와 이미지가 어떻게 보이는지 확인합니다. 마지막 발행은 편집자가 결정합니다.

개인 프로젝트 · 2026년 7월부터<br>
Python · Playwright · GitHub Actions · JavaScript · CSS

[운영 중인 블로그](https://won0322.tistory.com/) · [발행 준비 도구](https://seung-won-yu.github.io/blog-writing/) · [포트폴리오](https://seung-won-yu.github.io/portfolio/cases/blog/)

<br clear="right">

## 한 번 실행해 보기

Python 3.12와 시간대 데이터가 있는 환경에서 저장소 루트에서 실행합니다. 외부 요청이나 계정 없이 임시 폴더에서 두 날짜의 후보 파일과 초안 상태를 재현합니다.

```bash
python3 -m examples.editorial_handoff
```

| 재현한 상황 | 실제 판정 | 다음 동작 |
| --- | --- | --- |
| 수요일 수집 실패, 월요일 후보만 남음 | `RECOLLECT_REQUIRED` | 기존 파일을 보존하고 다시 수집 |
| 수요일 후보가 도착하고 수집 상태도 정상 | `READY` | 편집 단계로 전달 |
| 주제 선정과 텍스트 저장까지만 완료 | `CONTINUE_REQUIRED` | 이미지와 화면 검수 등 남은 작업 계속 |

[예제 코드](examples/editorial_handoff.py)에서 호출하는 두 함수는 운영에서도 사용하는 [inspect_inbox](blog_pipeline/collection/inbox_guard.py)와 [check_run](blog_pipeline/publishing/run_exit_check.py)입니다.

## 글 한 편이 독자에게 가기까지

| 단계 | 구현에서 내린 결정 | 코드와 검증 |
| --- | --- | --- |
| 주제 선정 | [생활 주제 수집기](blog_pipeline/collection/collect_life.py)와 [구글 한국어 자동완성](blog_pipeline/collection/google_discovery.py)으로 직접 비교해 볼 질문을 찾고 [검색 수요와 경쟁 글의 공백](agent/SEARCH_DEMAND.md)을 비교합니다. 금요일은 [IT 수집기](blog_pipeline/collection/collect_it.py)로 최근 질문과 과거 사례를 대조하고 재현합니다. 구글 상위 문서와 AI 개요에 빠진 조건, 직접 확인한 결과를 중시합니다. 네이버 검색량과 자사 유입을 채점하지 않습니다. 새 글을 우선하고 서로 다른 질문 세 개 이상이 탈락하면 기존 글의 빈틈을 검토합니다. | [검토 목록](blog_pipeline/publishing/selection_worklist.py) · [테스트](tests/test_selection_worklist.py) |
| 원고 제작 | AI가 조사와 초안 작성을 돕습니다. 입력한 원고와 저장한 원본의 일치 여부를 확인하고 티스토리용 HTML을 만듭니다. | [HTML 변환](blog_pipeline/publishing/export_tistory.py) · [원본 검사](blog_pipeline/publishing/daily_guard.py) |
| 화면 검수 | 전용 Chromium에서 1280×900과 390×844로 글을 엽니다. 표 너비, 코드 스크롤, 이미지와 캡션을 확인하고 사람이 캡처를 검토합니다. | [화면 검사](blog_pipeline/publishing/browser_qa.py) · [실제 브라우저 테스트](tests/test_browser_qa_live.py) |
| 배포와 발행 | GitHub Actions가 테스트와 이미지 검사를 거쳐 Pages에 발행 준비 도구를 배포합니다. 편집자가 티스토리 공개 여부를 결정합니다. | [배포 워크플로](.github/workflows/publish-drafts.yml) · [공개 파일 대조](blog_pipeline/publishing/pages_smoke.py) |

**자동화 범위** · 이 저장소에 수집기, 검증 코드, 변환기와 배포 절차가 있습니다. AI 편집과 이미지 생성에는 별도의 작업 환경이 필요합니다. 위 예제는 수집 결과의 인계와 완료 판정을 재현합니다.

## 실제로 확인한 두 장면

### 편집자에게는 표가 깨지는 이유가 보여야 합니다

[CSV를 Excel로 전달하는 글](https://won0322.tistory.com/259)은 명령어를 읽을 수 있어도 모바일에서 표와 코드가 잘리면 따라 하기 어렵습니다. PC에서 700px, 모바일에서 350px로 표의 머리와 본문 너비가 일치하는지 확인하고 긴 코드는 블록 안에서 가로로 스크롤했습니다.

[11월 23일분 검수 기록](reports/editorial-runs/2026-11-23.md) · 2026년 11월 26일 복구 실행에서 Chromium 검사 2개를 포함한 테스트 599개 통과, 이미지 94묶음 검사 실패 0건. 해당 실행의 기록이며 방문자 수나 검색 성과를 나타내지 않습니다.

### 독자는 필요한 문단으로 바로 이동할 수 있어야 합니다

[와이파이 연결 문제 글](https://won0322.tistory.com/242)에서 **글 순서**를 펼치고 세 번째 항목을 선택해 보세요. 원래 소제목을 그대로 사용해 이동하며, 저장한 글은 같은 브라우저에서 홈의 책갈피로 다시 열 수 있습니다.

[본문 목차와 저장 기능](design/haru/reader.js) · [반응형 스타일](design/haru/reader.css) · [구현 배경과 확인 방법](design/haru/)

## 테스트와 운영

```bash
python3 -m unittest tests.test_inbox_guard tests.test_run_exit_check
```

전체 검사에는 Pillow가 필요합니다. 전용 브라우저 검사는 별도 설치 후 선택해 실행합니다. [환경 설정과 운영 안내](OPERATIONS.md)에서 준비 방법을 확인할 수 있습니다.

- [검색 근거 관리](agent/SEARCH_DEMAND.md) · 새 검색 통계 원본은 로컬에 보관하고 공개 검증에는 선택한 검색어의 관측 여부와 해시를 사용합니다.
- [공개 범위 검사](blog_pipeline/collection/search_demand.py) · [원시 통계 차단 테스트](tests/test_import_search_demand.py)
- [화면 검수 기준](agent/BROWSER_QA.md) · [편집 완료 조건](agent/RUN_COMPLETION.md) · [저장소 동기화](agent/REPOSITORY_SYNC.md)

## 이용 안내

개인 프로젝트의 구현과 검증 과정을 공개합니다. 별도의 오픈소스 라이선스를 부여하지 않으며 코드와 콘텐츠의 재사용·재배포에는 작성자의 허락이 필요합니다.
