# 하루의 생활연구소 표지와 본문 그림

2026-12-22 이후 발행일의 새 글에 적용한다. 이전 발행일의 보완 글은 기존 삽화와 실제 생성 이력을 보존한다. 이 기준이 예전 표지 예시보다 우선한다. 티스토리 저장 권한은 바뀌지 않는다.

## 이미지 만들기 전

세 명령의 ID는 실제 원고 ID로 바꾼다. 화요일 예시는 2026-12-22, 금요일은 2026-12-25-automation이다.

```sh
sh scripts/blog-env python3 -m blog_pipeline.publishing.print_check brief ID
```

1. 출력한 references의 [홈 화풍 시트](../editorial/haru/haru-print.png)를 직접 열고 생성 도구에 참조 이미지로 제공한다. 시트의 네 칸 구도와 글자는 복제하지 않는다. 참조 파일이 손상됐다면 저장소의 해당 파일을 확인한다. 화요일에는 별도의 하루 캐릭터 시트도 열어 참조한다.
2. 대표를 imagegen으로 만든다. visual.cover.generation_prompt에 cover_prefix 전체와 공백 하나, 이 글의 사물·행동·빛·강조색을 붙인다. subject_terms 중 하나를 같은 표기로 포함한다. 실제 생성 요청에 그대로 쓰고 images.cover에도 같은 요청을 남긴다. 두 곳 모두 origin은 imagegen, korean_labels는 빈 배열로 기록한다. 실제로 사용하지 않은 문구를 사후에 덧붙이지 않는다.
3. 단일 장면 안에 핵심 사물 한두 개를 크게 그린다. 중앙 가로 55%, 세로 70% 안에 식별할 단서를 둔다. 아이보리 종이결, 짙은 남색이나 녹색 그림자, 색연필의 불균일한 결, 별색 3~4개, 노랑·주홍·민트 중 강조색 하나를 쓴다. 실사, 콜라주, 3D, 분할 화면, 로고, 문자, 숫자, 배지, 말풍선을 표지에 넣지 않는다.
4. options에서 실제 장면에 맞는 render_family를 골라 브리프와 결과에 동일하게 쓴다. flat_illustration은 넓은 색면, ink_drawing은 선과 빗금, tactile_paper는 종이결, macro_object는 사물의 일부를 확대한 판화다. 최근 세 편의 표현과 일곱 편의 구도를 대조한다. 화요일에는 하루가 옆에서 사물을 살피게 한다. 예를 들어 보조배터리 두 개를 뒷면으로 뒤집은 손과 짧은 케이블이 먼저 보이고, 작은 하루가 한쪽에 보인다. 구체적인 수치는 본문 비교표에 둔다.
5. 생성하는 본문 삽화는 body_anchor를 요청에 그대로 포함해 visual.assets와 images.visual_N에 기록한다. 도해의 짧은 한글 라벨과 선은 선명하게 유지한다. 화요일 본문만 네 컷과 대사, 캐릭터 참조 규칙을 적용한다. 캡처·주석 캡처·실측 차트는 실제 증거를 보존한다. 본문과 대표의 구도를 복제하지 않는다.

## 최종 WebP를 직접 검수

```sh
sh scripts/blog-env python3 -m blog_pipeline.publishing.print_check proof ID
```

대표는 1200×630 WebP, 256 KiB 이하로 만든다. 원본과 출력 inspect PNG를 열어 기준 시트, 대표 전체, 홈 365×226, 목록 226×119, 모바일 98×79와 93×77, 정사각형 97·66px 및 본문 390px를 확인한다. 채도·질감·중앙 명암 검사는 이상치만 찾는다. 실제 주제, 작은 글자, 잘림, 캐릭터 비중은 직접 판단한다.

- print_match는 기준 그림과 색면·그림자·종이결이 어울릴 때만 통과한다.
- no_text는 표지에 글자·숫자·가짜 문구가 없을 때만 통과한다.
- object_first는 주제 사물이 먼저 읽히고 화요일에도 인물이 시선을 빼앗지 않을 때만 통과한다.
- crops_clear는 모든 작은 크기에서 사물과 행동을 식별할 수 있을 때만 통과한다.

처음에는 haru_visual_review_required가 정상이다. 결함이 있으면 해당 그림을 다시 제작하고 최적화한 뒤 proof부터 반복한다. 전부 직접 확인한 뒤에만 출력한 review_template의 두 해시와 네 판정을 원고 visual.print_review에 기록한다. 확인한 항목만 true로 바꾼다. 원고에 로컬 경로를 남기지 않는다.

```sh
sh scripts/blog-env python3 -m blog_pipeline.publishing.print_check check ID
```

실패 사유를 수정하고 통과한 뒤 최종 HTML·발행 도우미를 재생성한다. 이후 이미지가 바뀌면 검수도 다시 한다. 최종 daily_guard, browser_qa의 1280/390 화면 검수와 배포 검증도 수행한다. 로컬 검수 PNG는 커밋하지 않는다.
