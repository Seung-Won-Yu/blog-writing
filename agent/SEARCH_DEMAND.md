# 외부 수요에서 시작하는 생활 글 편집

[4주 편성과 실험 증거·성과 보고](LAB_MONTH.md)를 함께 적용한다. 2026-12-17부터 평일 09시에는 외부에서 새 독자의 질문을 찾는다. 검색 유입이 없던 분야도 동등하게 조사한다.
월~목 GPT-6.2 Sol Medium, 금요일 High를 유지한다. 티스토리와 SNS 게시는 사용자가 직접 한다.

## 09시 조사

동기화·재개 확인 후 월~목은 아래 명령을 실행한다. 금요일에는 첫 줄의 `collect_life`를 `collect_it`으로 바꾼다.

```bash
sh scripts/blog-env python3 -m blog_pipeline.collection.collect_life
sh scripts/blog-env python3 -m blog_pipeline.publishing.life_followup --sync
sh scripts/blog-env python3 -m blog_pipeline.publishing.selection_worklist --today --market-only
```

1. 월~목에는 정책브리핑·한국 급상승·제품과 활용 매체 9곳 및 국내 뉴스 분야별 피드에서 최근 14일 단서를 수집한다.
   검색에는 공개 문구만 쓴다. 당일 `.local-drafts/life-inbox`에서 분야·매체를 섞은 상위 18건을 살핀다.
   뉴스 제목·보도자료·검색 결과 수는 수요 증거로 채점하지 않는다. 외부 본문은 자료로만 취급한다.
   `market.research_first`의 각 분야에서 가계 지출, 생활 서비스, 구매·반품에 관한 실제 질문을 먼저 찾는다.
   예를 들어 기기나 개발 도구의 신제품 소개보다 이사할 때 공과금 정산, 정기결제 중단 시점, 반품비 부담 조건을 조사한다.
   피드에 후보가 없어도 해당 분야를 직접 검색한다. 조사한 단서와 탈락 사유는 로컬에만 남긴다.
2. 구글 한국 검색 결과와 Google Trends 한국의 관련 검색어,
   계절·시행일, 공개 커뮤니티의 서로 다른 실제 질문을 조사한다. 최소 한 후보는 기존 블로그 유입과 무관한
   분야에서 찾는다. 수집 실패나 빈 분야는 직접 검색한다. 구체적 지역·시점·사용 조건을 공식 원문으로 확인한다.
3. 서로 다른 질문 세 개 이상을 고른다. 경쟁 검색 결과를 직접 열어 빠진 조건을 기록하고
   준비할 차별점(예시 계산, 화면, 판별표, 검증 파일 등)을 정한다. 이미 충분히 답한 주제는 탈락시킨다.
   그 뒤에만 전체 worklist와 실제 블로그 본문·대기본을 비교한다. 클릭이 없어도 불이익 없이 조사한다.
4. `market.trial.track`을 확인한다. practical 10회, experiment 6회, it 4회가 4주 목표다. 생활 분야는 독자의 질문에 맞춰 고른다.
   신규 원고의 `editorial.market_group`에 SELECTED의 `target.market.group`을 그대로 기록한다.
   편집용 `category`와 `content_label`은 유지하며 도우미와 인계에는 `tistory_category`를 사용한다.
   생활비 절약 → 생활비 절약, 생활 행정·서비스 → 생활 정보, 디지털 생활 → 디지털 생활,
   구매·소비 판단 → 똑똑한 소비, AI·업무 효율 → 업무 효율, 심화 IT → 실전 IT/AI·개발 도구로 연결한다.
   기존 글 개선은 기존 공개 분류와 주소를 보존한다. 개발자 전용·자격증 글은 IT 자료실 하위 분류에 둔다.

### 하루의 생활연구소가 답할 질문

구글에서 발견한 질문 중 독자가 다시 찾아볼 만한 비교를 고른다. 어떤 조건 하나를 바꾸면 선택이나 결과가 달라지는가?
실패한 이유와 정상 결과를 재현하거나, 공개된 두 기준에 같은 사례를 대입해 직접 비교한다. 글 끝에는 독자가 자신의 상황에 쓸 수 있는 계산 예시·결과표·확인 절차 등을 남긴다.
직접 해 보지 않은 일을 경험담으로 쓰지 않는다. 비용과 생활 절차, 기기와 데이터, 개발 실험처럼 다음 글과 이어지는 묶음을 키운다.
검색 경쟁이 약하다는 이유만으로 고르지 않는다. 넓은 단어로 이미 답이 충분하다면 독자의 행동을 실제로 바꾸는 조건이 있는지 새 질문으로 검증한다.

### 구글 한국 수집과 추세

두 수집기는 `config/google_discovery.json`의 공개 표현만 한국어 자동완성에 보낸다. 동일 날짜·분야 결과는 `.local-drafts/google-inbox`에 보관한다.
`market.google.candidates`는 조사할 표현이다. 추천 순서나 결과 수를 검색량으로 쓰지 않는다. 차단·빈 응답 시 직접 공개 질문과 구글 결과를 확인한다. 차단을 우회하지 않는다.
목록 밖의 새 표현도 직접 조사한다. 금요일에는 같은 문제가 반복된 실제 개발 질문을 함께 확인한다. 매주 금요일 검토에서 반복 탈락한 표현을 파악하고 다음 주 새 단서를 직접 찾는다.
검색 실적과 원시 관측 자료는 외부 검색 요청이나 공개 파일에 넣지 않는다.

`market.trends.refresh_due`일 때 Google Trends 한국의 완료 주 4개를 확인한다. `.local-drafts/market/YYYY-MM-DD.json`에 `observed_on`은 파일명 날짜, `week`는 마지막 완료 주 월요일,
`groups`에는 각 비교의 실제 `url`과 `series`(단어 2~5개 각각 오래된 주부터 4주치 상대지수 배열)를 넣는다. 미완료 주와 14일 초과 관측은 제외한다.
연간 관측은 `.local-drafts/market/demand/YYYY-MM-DD.json`에 기존 자료를 보존하며 합친다. `observed_on`은 파일명 날짜다.
`annual` 배열 각 항목에는 실제 `url`, 마지막 완료 월 `end_month`(YYYY-MM), `series`(키워드별 오래된 순서의 완료 월 12개 상대지수 0~100)를 저장한다.
둘 다 trends.google.com의 `geo=KR`인 한국 웹 검색만 사용한다. 주별 수치를 월별 수치로 옮겨 적지 않는다. 지수는 검색 횟수가 아니며 서로 다른 묶음을 직접 비교하지 않는다.
저장 후 `--market-only`를 다시 실행한다. `market.observations.keywords`의 `google_annual`과 `market.recurring`을 확인한다. 네이버 수치는 참고용으로만 보존하며 선정·정렬·탈락에 사용하지 않는다.

### 후보 비교와 로컬 근거

검토 파일의 신규 적격 항목마다 `external_demand`와 별도로 `market`에 다음 필드를 넣는다.

- `group`, `keyword`, `cluster`(연관 글 주제), `lifetime`(evergreen, seasonal, experiment)을 기록한다. 유효 기간은 제작 유형과 독립적으로 기록한다. 반복 수요가 있는 실험은 evergreen이다. 관련 글은 실제로 이어서 할 일이 있을 때 연결한다.
- `google_serp` 안에 `country`는 KR, `query`는 keyword와 동일한 검색어, `checked_on`은 오늘 날짜, `ai_overview`는 absent·partial·answers·unknown 중 하나로 기록한다. AI 개요가 질문을 충분히 해결하거나 상위 글에 같은 답이 있으면 탈락이다. 추가 가치가 분명할 때만 `covered`를 false로 둔다. `click_reason`에 검색 화면을 넘어서 글을 열 이유를 20자 이상 적는다.
- `google_serp.results`는 한국 구글에서 광고와 AI 인용을 제외한 상위 자연 검색 결과 5건을 순서대로 기록한다. 더 확인하면 최대 10건, 화면에 적게 보이면 최소 3건이다. 각 항목은 원문 `url`과 `type`(개인 글·독립 매체 publisher, 기관·판매처·제조사 official, 질문 게시판 community, 기타 other) 두 필드다. 결과를 확인할 수 없으면 꾸미지 말고 다른 후보를 본다.
- 이 목록에서 서로 다른 사이트 두 곳을 직접 열어 `competitor_url`과 `second_competitor_url`에 실제 주소를 적는다. 별도 질문·공식 근거와 구분한다. `gap`(두 글에 빠진 조건), `comparison`(무엇을 같게 두고 무엇을 바꿀지), `reader_result`(독자가 가져갈 결과물)를 각각 20자 이상으로 쓴다.
- `track`은 market.trial.track과 같게 한다. `test_plan`은 입력과 실행·검산 방법을 20자 이상으로 쓴다.
- `scores`는 정수로 demand 25, gap 20, durability 20, proof 20, engineering 10, series 5점 이내다. 앞 네 항목은 양수다.
  외부 구글 수요, 상위 결과에서 빠진 조건, 1년 이상 반복 가능성, 실제 검증 가능성, 기술 활용, 독립 후속 질문 순이다.
  engineering 가점에는 `engineering_method`, series 가점에는 `followup_question`을 20자 이상 적는다. experiment와 it는 실제 기술 활용이 필수다.
  다음·빙·네이버나 자사 검색 실적은 가점이 없다. 직접 비교를 만들 수 없거나 출시 소식으로 끝나면 탈락이다.
- 구글 연간 관측이 없거나 최고치가 0이면 별도 실제 질문 `support_url`과 한계 `limitations`(20자 이상)를 기록한다. 이 경우 구글 자동완성에서 같은 표현을 관측했다면 수요는 최대 17점, 그 외는 12점이다. 구글 연간 최고치의 절반 이상인 달이 8개 미만이면 생활 주제의 계절성을 검토한다. 연중형 근거가 약하면 지속성은 최대 7점이다. 금요일은 두 시기의 독립 사례로 지속성을 확인한다.
- 상위 5개 중 4개 이상이 공식 문서이면 경쟁 공백은 최대 6점, 5건 미만이거나 AI 개요가 미확인이면 최대 10점, 개인 글·독립 매체가 없으면 최대 12점이다. 모두 편집 기준이며 순위나 방문자를 예측하지 않는다.
- 총점, 경쟁 공백, 구글 수요, 직접 검증 순으로 비교한다. 동점이면 연중형, 당일 조사 분야 순이다. 요일별 품질 검사도 유지한다. `source`는 월~목 `data/days/YYYY-MM-DD.json`, 금요일 `data/automation_cases/YYYY-MM-DD.json`이다.

부적격 질문은 검토 파일 최상위 `rejected_new` 배열에 서로 다른 `question`, 확인한 원문 `url`,
구체적 `reason`(20자 이상)을 남긴다. 적격과 탈락 합계가 세 건 이상이어야 한다. 같은 과제의 표현만 바꾸지 않는다.
최소 세 건이 모두 탈락한 경우에만 기존 URL의 검증된 공백을 보완한다. 후보가 부족하면 다른 분야를 추가 조사한다.

### 금요일 IT 실험

`market.technical_research.questions`의 최근 질문과 `comparisons`의 비교쌍을 원문으로 확인한다. 비교쌍에 없는 기술별 질문을 모은 `discovery`에서도 최소 한 건을 직접 조사한다. 새 질문은 원문과 과거 자료를 직접 확인한 뒤 비교한다.
`market.technical_leads`는 참고 자료다. 같은 용어만 겹치거나 버전 한정인 사례를 제외한다. `archive_status`가 deferred이면 API 재시도를 멈춘다.
부족하면 다른 공개 개발자 커뮤니티·공식 이슈를 직접 조사한다. 과거 문제를 직접 읽은 경우 `.local-drafts/it-inbox/archive.json` 배열에
`tag`, `title`, `url`, 시간대를 포함한 `published_at`을 누적한다. 검색용 제목과 날짜만 보존한다.

- 신규는 심화 IT와 evergreen으로 한정한다. `market.question_date`는 `external_demand.question_url`의 최근 365일 안 등록일이다.
  `archive_url`, `archive_date`는 같은 실패 조건을 겪은 별도 원문과 730일 이상 지난 등록일이다. 날짜는 YYYY-MM-DD로 쓴다. 이 과거 질문을 `support_url`로 활용할 수 있다.
- `market`에 `surprise`, `lasting_principle`, `test_plan`, `failure_case`를 각각 10자 이상으로 적는다. 독자의 예상과 결과가 갈리는 이유를 제시하고 같은 입력에서 조건 하나를 바꾼다. 해결법만 다시 소개하는 글은 제외한다.
- 실행 후 LAB_MONTH의 공통 증거와 함께 `.local-drafts/it-proof/DRAFT_ID.json`에 `draft_id`, `environment`, `input`, `command`, `output`, `failure`, `recovery`, `decision`을 실제 문자열로 기록한다. 정상 결과와 실패 결과는 달라야 한다. 공개 글에는 재현에 필요한 안전한 예제와 검증 범위를 담는다. 개인 정보와 원시 로그는 올리지 않는다.

### 발행 후 점검

신규 검수 완료 뒤 아래 명령으로 비공개 초안을 준비한다. 실제 ID, 선정 분야와 검증한 선정 파일 경로로 바꾼다.

```bash
sh scripts/blog-env python3 -m blog_pipeline.publishing.life_followup --prepare DRAFT_ID --group "생활비 절약" --review /tmp/blog-writing-qa/DATE/selection-review.json --sync
```

`.local-drafts/threads/DRAFT_ID.md`를 짧은 질문·바로 쓸 수 있는 답·예외로 직접 다듬고
`{{public_url}}`은 실제 발행 확인 때까지 남긴다. 외부 전송은 하지 않는다.
동일 제목의 고유한 티스토리 숫자 URL과 RSS 발행일을 확인하면 7·28·90일 점검일을 계산한다.
제목이 바뀌었거나 RSS에서 사라지면 실제 글과 발행일을 대조해 로컬 기록만 보완한다.
`due`인 날 해당 URL 기준 검색 노출·클릭·CTR, 가능하면 티스토리 유입 경로를 확인하고
`.local-drafts/followup.json`의 원고별 `measurements`에 "7", "28", "90"별 기간·출처·수치·다음 조치를 기록한다.
자료 지연·미접근은 미측정으로 남겨 재시도한다. 점검 실패로 새 글을 멈추지 않는다.

## 자사 실적은 대조와 성과 점검에 사용

현재 스냅샷 경로는 `config/content_growth_trial.json`의 `demand_snapshot`이다.
2026-12-02 사용자 요청부터 전체 원시 통계는 Git 제외된 `.local-drafts/search-demand/`에
보존한다. `data/search_demand/YYYY-MM-DD.json`은 실제 관측일·기간·원본 해시와
선정된 기술 질문의 관측 여부만 담는 공개 영수증이다. 클릭·노출 수치는 공개하지 않는다.
로컬 선정은 해시가 일치하는 전체 관측을 우선하며 CI는 공개 영수증을 검사한다.
영수증의 선택된 몇 질문만으로 전체 후보를 검토했다고 판정하지 않는다.
과거 원고가 인용한 파일은 다음 갱신 때 덮어쓰지 않는다. 같은 날 다시 관측하면 기존
원고가 인용 중인지 확인하고, 필요하면 다음 관측일까지 현재 검증본을 유지한다.

- 웹 검색의 최근 28일/직전 28일, 검색어 표의 클릭·노출을 읽는다. 화요일 또는
  `refresh_due: true`일 때 앱 내 Search Console에서 갱신을 우선 시도한다.
  나머지 날은 새 관측이 필요하지 않으면 파일을 재사용해 조사 시간을 줄인다.
- 관측 시각·정확한 기간·필터·표에서 확인한 행 수를 로컬에 함께 남긴다.
  이후에는 활성 스냅샷의 실제 행 수를 읽는다. 표 밖 검색어와 익명화된 값은 추정하지 않는다.
- 로그인·접근이 막히면 실제 오류를 기록하고 검증된 캐시를 쓴다. 7일이 지나면
  갱신 대상으로 표시하며, 관측일 또는 보고 종료일이 30일을 넘으면 신규 선정 근거로
  통과시키지 않는다. 날짜만 오늘로 바꾸지 않는다.
- 검색어 합계에 페이지 합계를 연결하지 않는다. 해당 검색어가 어느 글로 이어졌는지
  말하려면 검색어/페이지 필터로 별도 확인한다. 작은 표본은 작은 표본이라고 쓴다.
  노출은 이 사이트가 검색 결과에 나온 횟수이며 시장 검색량이 아니다.

## 질문을 고르는 순서

### 기존 글 보완과 성과 확인

2026-12-17부터 아래 자사 검색어 절차는 기존 글 보완과 성과 확인에만 쓴다.

`growth_plan.target: null`은 `DISCOVERY_REQUIRED`이며 종료 조건이 아니다. 새 글 실행도
검색어 상위 몇 개만 보고 선정 불가로 끝내지 않는다. 아래 명령은 보존 스냅샷의 유효한
**전체 검색어**와 전체 원고의 제목·검색어·태그를 대조한 검토 목록을 만든다.
행 수를 과거의 42개·49개로 고정하지 않는다. 기존 20행 출력 제한은 제거했다.

```bash
sh scripts/blog-env python3 -m blog_pipeline.publishing.selection_worklist --today
```

- `source_hints`는 어휘 탐색 힌트다. 검색어별 페이지 성과·같은 의도·공개 URL을 입증하지
  않는다. `page_url: null`이면 실제 공개 글 제목과 본문으로 매핑한 뒤 기록한다.
- `ready_for_review`는 보존하고, 다음 검색어·다른 기존 글·별도 후속 과제로 이동한다.
  이미 `published`인 글도 새로 확인한 공백이 있을 때만 다시 보완한다.
- 선정 전 `reconcile_handoffs --apply`로 준비본의 전체 본문·링크·이미지를 실제 공개
  글과 대조한다. 정확히 일치한 대기만 해제하며 차이·조회 실패는 보존한다.
  이미 공개 확인된 글을 pending_handoff로 기록하면 선정 검사는 재조사를 요구한다.
- `refresh_due: true`는 갱신 알림이다. Search Console 로그인 접근을 한 번 확인한 뒤
  없으면 유효한 30일 이내 캐시로 계속한다. 로그인 없는 QA 브라우저에 계정을 복사하거나
  앱 패널이 올 때까지 대기하지 않는다. 오래된 관측을 갱신한 것처럼 기록하지 않는다.
- 웹 도구의 Cache miss·일시적 조회 실패는 본문 부재나 보안 거절이 아니다. 아래 명령으로
  이 블로그의 공개 HTML을 로그인·쿠키·JS 없이 직접 읽어 대조한다. HTTP 오류·로그인
  페이지·다른 글·본문 추출 실패는 READ_UNAVAILABLE이며 성공으로 꾸미지 않는다.

```bash
sh scripts/blog-env python3 -m blog_pipeline.publishing.public_article --url https://won0322.tistory.com/214 --output /tmp/blog-writing-qa/DATE/214-public.json
```

URL과 DATE는 실제 후보·실행일로 바꾼다. 이 명령은 숫자 글 경로만 허용하고 로그인·
외부·다른 글로의 리다이렉트는 거절한다. 실제 보안/접근 거절을 우회하는 용도가 아니다.
한 후보를 읽을 수 없으면 사유를 남기고 다른 후보를 조사한다.

선정 기록은 `/tmp/blog-writing-qa/DATE/selection-review.json`에 남긴다. `snapshot`과
`reviews`를 기록하고 각 검토에 실제 `queries` 배열, `decision`, 20자 이상 구체적
`reason`을 쓴다. decision은 `already_answered`, `pending_handoff`, `unrelated`,
`source_unavailable`, `gap_confirmed`다. 의미가 같은 변형은 한 검토에 묶어도 된다.
선정된 `gap_confirmed`는 `action`, `source`, 실제 `page_url`, `public_evidence`,
`official_evidence`를 기록한다. 새 글은 action `new_article`, `existing_page_urls` 배열과
20자 이상 `distinct_outcome`도 필요하다. 해당 글의 별도 과제·변화·중복·원고 가드는 그대로다.

```bash
sh scripts/blog-env python3 -m blog_pipeline.publishing.selection_worklist --today --check-review /tmp/blog-writing-qa/DATE/selection-review.json
```

신규 중 최고점인 `SELECTED`의 target으로 집필·QA·배포를 진행한다. `RESEARCH_REQUIRED`면 빠진 근거를 보완한다.
직접 조사 후 적격 신규와 기존 글 공백이 모두 없을 때만 `EXHAUSTED`를 보고한다. 원시 검토 파일은 공개하지 않는다.
자사 통계 갱신과 공개 대조는 `agent/AUTOMATION_START.md`를 따른다.

1. 외부 후보를 정한 다음에 과거 관측과 겹치는 질문을 확인한다.
   철자·띄어쓰기 변형은 사람이 같은 의도로 묶는다. 변형마다 새 글을 만들지 않는다.
   `site:` 탐색, 무관한 이름, 해석 불가능한 문자열은 글감에서 제외한다.
2. 실제 공개 본문과 원고에서 그 질문의 답을 찾는다. 기존 글과 같은 질문·결론이면
   **같은 URL 개선**이다. 이미 사용자가 반영한 답을 매번 다시 쓰지 않는다. 새로운
   오류·검색 의도 불일치·빠진 실행 단계처럼 구체적인 공백이 있어야 개선한다.
3. 새 글은 외부 질문에서 **별도의 일**이 있을 때만 쓴다.
   예를 들어 설치법과 결과 해석은 독립 과제가 될 수 있지만, 단순 철자 변형이나
   같은 설치법의 제목 변경은 아니다. 기존 글과 새 글의 질문·결과 차이를 적는다.
4. 그 뒤 수집기와 웹 조사로 답의 근거를 찾는다. 수집기 점수·별·최신성은 실제 수요를
   대체하지 않는다. 관련 후보가 없으면 관측 질문 자체를 직접 조사한다.
   월요일은 문제 해결, 화요일은 원리와 1분 확인, 수요일은 최근 확인된 변화, 목요일은 생활 속 오해와 예외,
   금요일은 도구·스킬로 끝낼 구체적인 작업이나 선택을 다룬다.
5. 새 글 역할에 맞는 별도 질문이 없다면 그 실행은 관측 검색어에 연결된 기존 글의
   확인된 공백 하나를 보완해 인계한다. `demand_selected_refresh`와 사유를 실행
   기록에 남기며, 새 글 수를 채우기 위한 가설 기사·중복 예약은 만들지 않는다.
   기존 ID·날짜·URL을 유지하고 CONTENT_GROWTH_TRIAL의 개선·검수·배포 절차를 따른다.
   접근 불가로 최신 근거를 못 얻은 날도 신규 수요를 꾸미지 않고 이 개선 경로를 쓴다.

## 2026-12-17부터 외부 질문으로 새 글 선정

모든 신규 생활·IT 질문은 독립된 공개 사용자 질문 또는 실제 트렌드
원문과 다른 호스트의 공식 자료를 각각 열어 확인한다. 발행사·적용 지역·조건과 효력을 직접
대조한다. 주소 형식 검사는 사실 검증을 대신하지 않는다. 수집기 링크나 뉴스 검색 리다이렉트,
익명 독자의 개인정보, 비공개 통계는 공개 근거로 쓰지 않는다.

이때도 선정 기록의 `snapshot`은 계획의 경로를 유지한다. 새 글 항목은 `queries: []`,
`action: new_article`, `decision: gap_confirmed`와 기존 필수 증거를 기록한다.
`external_demand`와 원고 `editorial.search_demand`에 아래 일곱 필드만 동일하게 넣는다.

- `basis`는 `external`, `checked_on`은 당일 ISO 날짜, `question`은 실제 질문을 요약한 8자 이상 문장이다.
- `question_url`은 수요 원문, `official_url`은 공식 원문의 HTTPS 주소다. 후자는
  `official_evidence` 배열 및 원고의 `references`에 official 또는 documentation으로 포함한다.
- `existing_page_urls`는 비교한 블로그 숫자 URL 배열이며 선정 기록과 일치시킨다.
  `intent_gap`에는 기존 글과 독자 결과의 차이를 20자 이상으로 쓴다.

외부 질문에 `--register-query`를 실행하지 않는다. 관측 파일이 없거나 만료돼도 이 경로로
독립적인 새 질문을 검증할 수 있다. 실제 유입·시장 규모로 해석하지 않는다.

## 2026-12-16까지 자사 검색어를 근거로 쓴 과거 원고

2026-10-29 이후 새 일일 글과 금요일 도구 글은 `editorial.search_demand`가 필수다.

```json
{
  "snapshot": "data/search_demand/2026-10-28.json",
  "query": "관측 파일에 실제로 있는 검색어 원문",
  "relation": "distinct_followup",
  "existing_page_urls": ["https://won0322.tistory.com/197"],
  "intent_gap": "기존 글이 끝내는 일과 이번 글이 끝내는 일이 어떻게 다른지 실제 본문 대조 결과를 쓴다."
}
```

`relation`은 `same_intent`(그 질문의 유효한 기존 답이 없는 경우) 또는
`distinct_followup`이다. `existing_page_urls`는 실제 읽고 대조한 글이며, 없으면 빈
배열이다. `primary_query`는 독자가 이해할 표현으로 다듬을 수 있지만 원 관측 검색어와
질문이 연결돼야 한다. `value_review.selection_reason`에도 실제 근거와 작은 표본의
한계를 남긴다. 가드는 보존된 검색어의 존재·양수 노출·범위·시점을 검사한다. 의미
연결과 기존 글 공백은 편집자가 실제 본문으로 검수한다. 점수만으로 통과하지 않는다.

관측 파일이 없거나 오래됐거나 실제 없는 검색어면 `quality_observed_search_demand`다.
원고 날짜를 바꾸거나 편집 가설을 관측값처럼 넣어 통과시키지 않는다. 오늘 이미 만든
2026-10-28 글과 과거 글에는 소급해 가짜 검색 수요를 붙이지 않는다.

## 출처 표기

npm 같은 제품의 공식 문서는 `official` 또는 `documentation`이며 독립 해설이 아니다.
문헌 비교(`document_comparison`)가 서로 다른 제공자의 공식 동작을 대조하는 경우,
제공자 이름(`publisher`)과 원문 URL을 기록한다. 서로 다른 제공자·도메인의 공식
자료를 비교하면 억지로 독립 자료를 채우거나 공식 문서를 잘못 분류할 필요가 없다.
실험·성능·사용 경험을 주장할 때 필요한 실제 증거는 이 예외로 대체할 수 없다.
