# 하루의 생활연구소 4주 운영

개발자가 일상의 질문을 직접 비교하고 검증한다. 독자는 자신의 조건에 맞는 선택과 확인법을 얻는다.
2026-12-17부터 신규 주제의 검색과 순위는 SEARCH_DEMAND와 아래 기준이 우선한다. 요일별 기존 원고 형식·품질 검사와 공개 경계는 유지한다.

## 09시 제작

1. `growth_plan --today`의 trial_slot과 `selection_worklist --today --market-only`의 market.trial을 확인한다. 주말에는 제작하지 않는다.
2. 평일 20회 중 생활 문제 10회, 비교 실험 6회, 심화 IT 4회가 목표다. 분야별 개수나 발표일 때문에 답이 뻔한 글을 고르지 않는다.
   - 월 practical은 같은 주문·사용량에서 지출이 달라지는 조건을 계산한다. 화 practical은 일상의 원리를 1분 안에 확인하는 방법과 예외를 보여 준다.
   - 수 experiment는 동일 파일·환경에서 설정 한 가지만 바꾸고 전후 결과를 직접 얻는다. DAILY_EDITOR의 documented_setting_change 경로를 먼저 쓴다.
   - 목은 손해를 부르는 오해와 예외를 검증한다. 12/17과 12/31은 experiment, 12/24와 1/7은 practical이다. 이후에도 격주로 이어간다.
   - 금 it는 SEARCH_DEMAND의 에이전트 스킬·모델·작업 흐름·평가 방법을 순환 조사한다. 연구 해설은 공개된 두 조건을 대조하고 실행기는 같은 입력으로 직접 검증한다.
3. 외부 독자 질문을 세 가지 이상 조사한다. 기존 상위 글과 공식 안내에 이미 충분한 답이 있는지 먼저 읽는다. 블로그 실적은 선정에 쓰지 않는다.
   측정이 불가능하면 실제로 실행 가능한 다른 질문을 조사한다. 공백이 없을 때만 기존 보완 절차를 따른다. 숫자를 맞추기 위해 실험을 꾸미지 않는다.
4. 글의 첫 단락에서 어떤 조건에서 무엇을 할지 답한다. 실제 사용한 입력과 바꾼 변수 하나, 전후 결과, 예외와 확인 절차를 보여 준다.
   공식 정책에 대입한 가상 계산은 가정·기준일과 출처를 표시한다. 실측과 구분한다. 독자에게 쓸모 있는 표·샘플·판별법 하나를 남긴다.
   생활 글에서 기술 설명은 독자가 따라 할 수준으로 제한한다. 몰라도 결론을 이해할 수 있게 한다.
5. 실험은 공개 가능한 합성 데이터로 재현하고 원본을 보존한다. 실행 명령·실제 출력·비교 조건을 남기고 오류나 반례도 설명한다.
   금요일에는 문제·가설·근거·실패·결정 순으로 재사용할 평가표나 테스트를 검토한다. 한 달에 1~2개만 도구 후보로 추린다.
   해당 글의 실험 자료는 로컬에 분리한다. 별도 저장소나 포트폴리오에 자동 게시하지 않는다. 티스토리와 SNS는 직접 발행한다.

## 원고 인계 전 확인

선정 파일의 market에서 track과 keyword를 그대로 가져온다. 생활은 `.local-drafts/life-proof/DRAFT_ID.json`,
금요일은 `.local-drafts/it-proof/DRAFT_ID.json`에 아래 키를 기록한다. 값은 모두 실제 문자열이다.

- 공통으로 draft_id, track, keyword, input(입력·가정), variable(바꾼 조건), before, after, decision, limits를 적는다.
- before와 after는 조건을 포함한 전후 결과, decision은 독자의 판단, limits는 한계다. 네 값은 서로 다른 본문 인용으로 각각 공백 제외 6자 이상이다.
- 금요일은 선정 파일과 같은 evidence_mode, study_url과 metric(본문에 실제로 쓴 지표명), scope(버전·과제·표본 범위), artifact(독자용 평가표나 테스트)를 남긴다. study_url은 본문에 링크한다.
- experiment와 금요일 run에는 environment, command(명령 또는 재현 동작), output을 추가한다. run은 failure와 recovery도 넣는다.
- 금요일 research는 실행 명령·출력을 요구하지 않는다. input과 variable은 연구의 과제와 비교 조건, before와 after는 출처가 확인된 대조 결과다.
- 실제 자료와 결과를 직접 대조한다. 이미지 생성물은 실측 근거가 될 수 없다. 내보낸 최종 HTML과 인용 문구를 맞춘다.
- 신규는 최종 QA 후 커밋 전에 SEARCH_DEMAND의 life_followup --prepare 명령을 실행한다. 실패하면 원인부터 바로잡는다.
  원고 ID와 실제 공개 제목을 대조하고, RSS의 정확한 제목 일치가 없으면 공개 본문·숫자 URL과 발행 시각을 확인한 뒤에만 로컬 기록을 보완한다.

## 같은 길이의 두 기간 비교

한국 시각 기준 원고와 발행일을 관리한다. 검색 실적은 Search Console에 표시되는 날짜 기준으로 두 기간을 고정한다.
11/19~12/16이 기준 기간이고 12/17~1/13이 실험 기간이다. 예전 11/15~12/12 자료나 매주 바뀌는 최근 28일 자료로 대체하지 않는다.

- 평일마다 동기화 후 아래 첫 명령을 실행한다. 주간 점검은 화요일, 첫 비교 보고는 2027-01-14이다. 그날 실행을 놓치면 다음 실행에 보고한다.
- 12/22 화요일부터 기준 기간 미확보 시, 1/14부터 실험 기간 미확보 시 제공된 인증 UI에서 해당 기간을 확인한다.
  https://won0322.tistory.com/ 속성, 웹 검색, 추가 필터 없음, 날짜 확정 상태를 직접 확인한다. 기간별로 비교를 끄고 맞춤 날짜를 지정해 공식 CSV ZIP을 각각 내보낸다.
  일반 검색어 갱신용 비교 ZIP과 분리한다. 화면을 원상 복구한다. 파일 경로는 실제 경로로 바꾼다. 이미 보존한 기간을 덮어쓰지 않는다.

```sh
sh scripts/blog-env python3 -m blog_pipeline.publishing.trial_report
sh scripts/blog-env python3 -m blog_pipeline.publishing.trial_report --baseline BEFORE.zip --confirmed-unfiltered-web
sh scripts/blog-env python3 -m blog_pipeline.publishing.trial_report --trial AFTER.zip --confirmed-unfiltered-web
```

- 저장 위치는 Git 제외된 `.local-drafts/search-demand/lab-2026-12/`다. 상태 OPEN은 기간 진행 중, NEEDS_EXPORT는 자료 대기, COMPARED는 양쪽 확보를 뜻한다.
  지연·로그인 만료·파일 형식 오류는 미측정 사유를 기록한다. 1/14에는 확보한 범위와 누락을 먼저 보고하고, 다음 평일에 미확보 기간을 재확인한다.
  오류가 있어도 당일 제작은 계속한다. 동시에 다시 로그인하거나 개인 프로필에서 인증을 복사하지 않는다.
- 실제 발행일부터 첫 7·28·90일이 끝나면 해당 URL 필터의 확정된 웹 실적을 확인한다. `.local-drafts/followup.json` 각 원고의 measurements 안에
  "7", "28", "90"을 키로 두고 source는 GSC, url은 해당 공개 주소, start는 발행일, end는 시작일 포함 N일째 날짜(YYYY-MM-DD), clicks와 impressions는 정수로 기록한다.
  지연이면 해당 키를 비워 둔다. 기간 전체 합계를 개별 글 첫 7일 실적으로 쓰지 않는다. 신규·기존 보완·검수 대기·기간 밖 공개를 구분한다.
- 같은 정의로 측정할 수 있는 경우에만 optional.json의 baseline과 trial에 각각 start, end, source 및 확인한 returning_visitors, related_clicks, tool_uses, github_clicks를 정수로 기록한다.
  추적 수단이 없으면 미측정이다. 사이트 변경이나 별도 추적 스크립트 설치는 하지 않는다.
- 총 클릭·노출과 CTR 변화(%p), 이번 내보내기에서 새로 보이는 검색어 수, 실제 공개 수와 유형별 동일 경과일 중앙값·표본 수를 보고한다.
  검색어 목록은 일부가 생략될 수 있다. 사이트 전체 변화가 기존 글에 몰렸는지 확인한다. 노출이 없으면 색인·수요를, 노출 대비 클릭이 적으면 제목·검색 의도를 조사한다.
  특정 유형에 측정된 글이 3개 미만이면 판단을 보류한다. 충분할 때 다음 달 유지·확대·축소 제안과 근거를 비공개로 남기고 보고한다.
  전체 결과가 확정되면 final.md로 한 번 기록하고 같은 비교를 반복하지 않는다. 이후에는 글별 28·90일 추적과 기존 평일 제작을 계속한다.
