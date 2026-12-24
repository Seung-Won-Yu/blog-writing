# 월~금 09:00 예약의 공통 실행 절차

2026-12-22부터 평일 새 글은 [하루 표지 기준](HARU_PRINT.md)을 먼저 읽는다. 이미지 기획 전 print_check brief, WebP 최적화 후 proof와 직접 검수, 최종 HTML 내보내기 전 check를 실행한다. 이 규칙은 과거 표지 허용 문구보다 우선한다.

2026-12-24부터 평일 새 글의 본문은 [클로드 본문 쓰기](CLAUDE_WRITER.md)를 따른다. 코덱스는 사실 초안까지 쓰고, 문장은 claude_writer가 쓴다.

월~금 글은 [GitHub 예약](CLOUD_DRAFT.md)이 자정 이후 먼저 준비한다. 동기화한 main에 같은 날짜 원고가 있으면 새로 쓰지 않는다. 금요일도 `-automation` 원고를 따로 만들지 않는다. 검사 결과와 화면만 확인하고 보고한다.

2026-12-17부터 평일은 [생활연구소 실험](LAB_MONTH.md)과 SEARCH_DEMAND 기준을 적용한다.
신규는 외부 질문만으로 선정한다. RSS 동기화 뒤 trial_report로 고정 기간을 점검하고, 새 글은 실제 비교 자료와 최종 본문을 life_followup으로 대조한 뒤 커밋한다.


2026-12-02 복구: 오래된 검색어 42개와 이미 공개 반영된 검수 대기를 반복해서
선정 소진으로 처리했던 문제를 바로잡는다. 기존 주제·품질·권한 계약을 완화하지 않는다.
삭제한 채팅 대신 저장소와 `.local-drafts`를 재개 입력으로 쓴다.

각 실행에서 어제까지의 누락을 확인한다. RSS 동기화 뒤 `sh scripts/blog-env python3 -m blog_pipeline.publishing.schedule_audit`와 작업 목록의 market.previous_slots가 최근 14일의 평일 기록을 대조한다.
기록이 없으면 실제 예약 실행 내역·원고·배포 이력을 확인한다. 기존 묶음은 재개하고, 원고가 없으면 날짜와 원인을 보고하되 당일 글을 먼저 완주한다. 예약 실행 자체가 호출되지 않으면 다음 실행에서 감지한다.
이미 승인된 추가 원고는 정규 원고와 별도로 보존한다. 승인 확인 후 누락일 기준 .local-drafts/YYYY-MM-DD.recovery.json에 {"approved":true,"draft_id":"실제추가원고날짜-automation"}을 남긴다. RECOVERY_PENDING은 중복 작업 없이 해당 실행 이력만 확인한다. 원래 날짜의 차단 기록과 정규 원고 기록은 보존한다. 배포·공개 검수 완료 후에만 해당 추가 원고의 실제 완료 기록 사본을 누락일 기준 .local-drafts/YYYY-MM-DD.replacement.json에 둔다. 과거 날짜·클릭 수를 소급 생성하지 않는다.
실패한 채널만 있어도 공개 질문과 경쟁 자료를 직접 조사한다. 네트워크 차단은 승인 절차로 해결하고 403·429 응답은 우회하지 않는다.

1. 실제 Git 루트에서 `sh scripts/blog-env git --version`, 같은 래퍼의
   `python3 --version`을 확인한다. 모든 Git·Python 셸 명령에 래퍼를 쓴다.
   한국 시각 09:00 전에 호출되면 시각을 확인하고 09:00 이후 제작한다.
   REPOSITORY_SYNC의 preflight·ff-only 동기화와 publish_bundle 재개 검사를 먼저 수행한다.
   다른 사용자 파일을 삭제·stash·임의 커밋하지 않는다. 우리 보고서도 끝에 정리한다.
2. RUN_COMPLETION, BROWSER_QA, SEARCH_DEMAND, CONTENT_GROWTH_TRIAL을 읽는다.
   `browser_qa --preflight`로 로그인 없는 전용 Chromium을 확인한다. 앱 패널·iab·
   open_in_codex queued는 예약 검수의 선행조건이 아니다. 서버는 선택 원고만 제공하는
   127.0.0.1이다. 의존성은 없을 때만 requirements-browser.txt와 Chromium only-shell을
   준비한다. bind·실행 권한이 제한되면 같은 명령의 정식 승인을 요청한다.
   명시적 거절은 우회하지 않으며 개인 프로필·쿠키·계정·전역 권한은 변경하지 않는다.
3. 09시 월~목은 생활 후보를 수집한다. 금요일에는 아래 첫 줄을 `sh scripts/blog-env python3 -m blog_pipeline.collection.collect_it`로 바꾼다.
   market.collection의 failures와 manual을 읽고, 누락된 채널은 정상 자료와 직접 검색으로 보완한다. 보조 피드 오류만으로 전체 작업을 종료하지 않는다.
   구글 한국 검색을 먼저 확인한다. 자동완성은 조사 단서이며 네이버 검색량은 채점하지 않는다. 상위 결과와 AI 개요를 확인하고 조건을 바꾼 직접 비교와 독자가 재사용할 결과가 있는 질문을 선정한다. 구체적인 필드와 기준은 agent/SEARCH_DEMAND.md를 따른다.

   ```bash
   sh scripts/blog-env python3 -m blog_pipeline.collection.collect_life
   sh scripts/blog-env python3 -m blog_pipeline.publishing.life_followup --sync
   sh scripts/blog-env python3 -m blog_pipeline.publishing.selection_worklist --market-only
   sh scripts/blog-env python3 -m blog_pipeline.publishing.reconcile_handoffs --apply --report /tmp/blog-writing-qa/DATE/handoff-reconciliation.json
   sh scripts/blog-env python3 -m blog_pipeline.collection.search_demand --today
   sh scripts/blog-env python3 -m blog_pipeline.publishing.growth_plan --today
   sh scripts/blog-env python3 -m blog_pipeline.publishing.selection_worklist --today
   ```

   DATE는 실제 실행일이다. 대조는 공개 본문 전체·링크·이미지의 일치를 요구한다.
   일치한 대기본만 published로 바꾸며, 차이나 조회 실패가 남은 것은 보존한다.
   부분 키워드 일치나 과거 사용자 승인만으로 공개 반영을 추정하지 않는다.
4. 화요일 또는 `refresh_due: true`이면 실제 Search Console 비교 표를 갱신한다.
   현재 제공된 브라우저 목록에서 접근 가능한 인증 UI를 확인한다. 특정 브라우저 ID를
   고정하거나 로그인 없는 QA 프로필에 인증을 복사하지 않는다. 최근 28일/직전 28일의
   정확한 날짜·검색 유형·필터를 화면에서 읽고 공식 CSV ZIP을 내보낸다. 다음 명령의
   경로와 날짜는 실제 화면 값으로 바꾼다.

   ```bash
   sh scripts/blog-env python3 -m blog_pipeline.collection.import_search_demand --export ACTUAL.zip --current-start YYYY-MM-DD --current-end YYYY-MM-DD --previous-start YYYY-MM-DD --previous-end YYYY-MM-DD --activate
   ```

   원시 검색 통계는 사용자가 공개하지 않도록 요청했다. 전체 검색어와 클릭·노출 수치는
   Git 제외된 `.local-drafts/search-demand/`에만 보존한다. import 명령은 공개 경로에
   원본 해시와 선정 질문 관측 여부만 담을 수 있는 영수증을 만든다. 보고서·커밋·Pages에
   원시 표나 수치를 복사하지 않는다. 선택한 기술 질문 외의 검색어 목록도 내보내지 않는다.
   검색어 CSV의 반복된 비교 열 이름은 위치로 구분한다. 페이지 합계와 연결하지 않는다.
   새 스냅샷 활성화 뒤 worklist를 다시 만든다. 행 수는 현재 결과를 읽으며 42·49개로
   고정하지 않는다. 관측 날짜만 고쳐 캐시를 최신처럼 만들지 않는다.
   브라우저·로그인 접근이 없으면 실제 오류와 KST 시각을 기록하고 유효한 캐시로 계속한다.
   통계 갱신 실패 시 selection-review.json에
   `search_refresh_attempt: {status: "unavailable", checked_at: 실제시간대포함시각,
   reason: 20자이상구체적접근불가사유}`가 필요하다. 어제의 실패를 복사하지 않는다.
5. 외부 추세와 공개 질문에서 새 질문 3개 이상을 조사해 실제 공개 본문과 공식 자료에 대조한다.
   2026-12-22부터 market.assignment를 먼저 확인한다. 지정일에는 지정 질문과 두 비교 대상을 유지하고 다른 두 질문도 조사한다. 지정 과제는 수요 증거가 아니다.
   12월 22일 화요일은 보조배터리 정격 용량 비교다. verify_assigned_topic이면 같은 과제에서 근거와 비교 조건을 보완한다. 다른 글로 바꾸거나 과거 글 보완으로 소진 처리하지 않는다.
   아래 후보를 검사할 때 SEARCH_DEMAND의 solves_task·counter_search.kind와 도구 대조 기록을 적용한다.
   market.collection.research_queue에서 서로 다른 과제를 고른다. case_query로 실제 제약을, competitor_query로 더 넓은 대체 검색어의 강한 경쟁 글을 찾는다.
   신규 후보마다 market.reader_case와 market.counter_search를 기록한다. held는 근거를 보강하거나 다른 후보로 교체한다. 점수만으로 채택하지 않는다.
   SEARCH_DEMAND의 market·external_demand 형식을 적용한다. 신규 선정에는 자사 통계 수치를 쓰지 않는다. 2026-12-24부터 화·목은 `config/proven_topics.json`의 후속 질문을 먼저 조사하고, 검색어는 `google_discovery --check`로 자동완성에 있는지 확인한다. 금요일은 실제 에이전트 과제와 독립 평가를 읽고 연구 해설과 직접 실행을 구분한다. 검수 후 신규는 SEARCH_DEMAND의 `life_followup --prepare`에 선정 파일을 `--review`로 전달한다. 수집이 비면 직접 조사한다.
   기존 글 보완이나 소진 판단 전에는 rejected_new에 서로 다른 탈락 근거 세 건 이상을 남긴다.
   어휘 힌트는 URL 매핑이나 유입 통계가 아니다. 공개 읽기 실패에는 public_article의
   숫자 URL 조회를 쓰며 실제 보안 거절은 우회하지 않는다. ready_for_review는 재작성하지
   않고 다음 의도로 이동한다. 이미 published인 글도 새 공백이 있어야 재보완한다.
   같은 질문이 있으면 다음 신규 후보를 확인한다. 새 글 역할에 맞는 별도 결과가 없으면 확인된 공백의
   `demand_selected_refresh`를 수행한다. 최근 변화나 검색 수요를 꾸며 글 수를 채우지 않는다.
   review를 selection_worklist --check-review로 검사한다. 신규 SELECTED의 writing_brief를 읽고 LAB_MONTH의 집필·검증 절차를 따른다.
   글과 이미지를 만들기 전에 writing_brief.story_plan과 LAB_MONTH의 ‘집필 전 구성안’을 따른다. 원문 두 편을 읽고 각각의 목적과 전개, 가져올 장점과 우리 글의 순서를 비공개 proof에 먼저 적는다.
   2026-12-22부터 모든 요일에 LAB_MONTH 필자 말투의 교정 절차를 적용한다. 직전 두 편과 도입과 끝을 비교하고 --check-source의 edit_notes를 검토한다. 반복 문장이 검출되면 같은 글을 다시 고쳐 근거 인용까지 재검증한다. 보완 글도 동일하게 읽는다.
   12월 18일부터 월~금 모두 LAB_MONTH ‘하루의 생활연구소 필자 말투’와 writing_brief.author_voice를 적용한다. 새 글은 editorial.opening(독자의 상황과 첫 판단)과 bridge(그래도 막히는 지점)를 구분한다. 2026-12-24부터 인사말과 30초 요약 상자는 화면에 넣지 않는다. 직전 원고와 도입·맺음말을 대조하고, 글 중간과 끝에도 같은 사람이 이야기하는지 읽어 본다. 보완 글은 기존 형식 안에서 같은 말투로 다듬는다.
   신규 글은 writing_brief.story_prompt에 맞춰 editorial.story_heading(첫 장면의 소제목)과 opening(35~110자)을 작성한다. 집필 뒤 story_plan.evidence에 첫 근거를 인용한다. 누락되면 그 부분을 보완하고 같은 실행에서 다시 검사한다.
   집필 후 LAB_MONTH의 steps·success·fallback·deliverable을 실제 본문에서 인용해 원고와 최종 HTML 모두 검사한다.
   미선정 종료는 외부 비교와 기존 글 공백 확인 후 EXHAUSTED일 때만 한다.
6. 자사 관측을 근거로 선정한 경우에만 `import_search_demand --snapshot data/search_demand/실제관측일.json
   --register-query "선정한 기술 질문"`으로 그 질문의 관측 여부만 공개 근거에 등록한다.
   이는 로컬 원시 관측에 실제 양수 노출이 있는 질문만 허용하며 수치를 내보내지 않는다.
   CI는 이 영수증으로 선정 근거를 검사한다. 로컬 원시 관측이 없으면 영수증 일부만으로
   전체 후보 소진을 결론내리지 않고 실제 통계 접근을 시도한다.
   선정된 실제 ID를 `.local-drafts/실행일.run.json`에 기록한다. 기존 글은 ID·최초
   발행일·URL·유효 이미지를 유지한다. 정식 원고 → source-only 가드 → 신규 life_followup --check-source →
   claude_writer run ID → --check-source 재검사 → 이미지 → HTML →
   browser_qa --draft-id 실제ID → 가드·테스트·publish_bundle → 단일 커밋을 마친다.
   CAPTURED는 시각 승인이 아니다. PNG를 직접 열어 PC 1280·모바일 390의 실제 너비,
   표 안팎 폭·스크롤, 이미지 로딩·비율·잘림, 코드·말풍선 가독성을 확인한다.
   기존 글 보완 시에만 큐를 ready_for_review로 바꾸고 실제 검수일 refreshed_on을 기록한다. 모든 글은 도우미를 재빌드한다.
7. 원격 쓰기는 로컬 검사·단일 커밋 후 최신 preflight가 READY일 때만 아래 정확한
   origin/main 전송을 한다. 이 저장소 main과 이에 따른 Actions·Pages는 사용자가 승인했다.

   ```bash
   sh scripts/blog-env python3 -m blog_pipeline.publishing.repository_sync push --remote origin --ref main
   ```

   원시 push·force·rebase·reset·다른 목적지는 쓰지 않는다. 전역 gh 계정은 바꾸지 않는다.
   DNS/timeout/5xx는 REPOSITORY_SYNC의 제한 재시도, 인증·권한·분기는 해당 차단 상태로
   기록한다. 차단이 없으면 Actions·pages_smoke·browser_qa --draft-id 실제ID --published까지
   같은 실행에서 확인한다. 공개 파일 해시와 실제 화면을 대조한다.
8. 최종 답변 전 run_exit_check를 실행한다. CONTINUE_REQUIRED면 계속한다.
   초안 저장·10시 도달·수집 결과만으로 끝내지 않는다. 실제 차단은 오류와 증거를 남긴다.
   티스토리 저장·광고 변경·재심사는 자동 수행하지 않는다. 인계 링크는 도우미의
   `?draft=실제ID`이며 생성하지 않은 오늘 날짜의 preview 주소를 추측하지 않는다.

이 절차는 매일 새 글이나 외부 서비스의 가용성·검색 성과를 보장하지 않는다.
