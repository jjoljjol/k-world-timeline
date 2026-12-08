# K-World Timeline

한국사와 세계사를 **한 화면에서 동시에** 보는 연대기 웹앱. 구석기 시대부터 오늘까지 한국사 사건을 시간축으로 세우고, 같은 무렵의 세계사 사건을 오른쪽에 나란히 놓습니다. 수능·공무원 출제 표시와 핵심빈출 필터, 암기 모드, 검색을 갖췄습니다.

- 앱: <https://jjoljjol.github.io/k-world-timeline/>
- 설치 없이 브라우저에서 열리고, 홈 화면에 추가하면 오프라인에서도 동작합니다(PWA).
- 서버도 계정도 없습니다. 북마크와 학습 기록은 브라우저(localStorage)에만 남습니다.

## 무엇이 들어 있나

| 구분 | 건수 |
| --- | ---: |
| 전체 | 266 |
| 한국사 | 174 |
| 세계사 | 92 |
| 수능 표시 | 227 |
| 공무원 표시 | 187 |
| 핵심빈출 | 120 |

시대 구분은 6개입니다: 선사·고조선 / 삼국·가야·남북국 / 고려 / 조선 전기·후기 / 근대·일제강점기 / 현대.

## 화면

- **데스크톱(1280×800)**: 왼쪽 한국사 · 가운데 연도 축 · 오른쪽 세계사. 같은 무렵의 사건이 같은 줄에 놓입니다.
- **모바일(390×844)**: 같은 2열 구조를 압축해 한 화면에 양쪽 흐름을 함께 보여 주고, 카드를 누르면 상세 모달이 열립니다.
- **필터**: 전체 / 수능 / 공무원 / 핵심빈출, 보기: 동시 비교 / 한국사 / 세계사(모바일은 ⇄ 버튼으로 전환).
- **암기 모드**: 사건명·연도를 가리고, 카드를 눌러 하나씩 확인합니다.
- **검색**: 연도·인물·키워드·사료 키워드로 찾습니다.
- **북마크·외운 사건**: localStorage에 저장됩니다.
- **시대 점프 바**: 6개 시대로 바로 이동합니다.

## 구조

```
index.html            화면 뼈대 (AdSense, PWA 매니페스트, 접근성 마크업)
styles.css            반응형 스타일 (데스크톱 2열 / 모바일 컴팩트 2열)
app.js                데이터 로드, 정렬·정렬(alignment), 필터·검색·모달·저장
data/timeline.json    배포용 데이터 (parts 를 합쳐 생성)
data/parts/*.json     시대별 원본 데이터 (00-eras + 01~06 사건)
scripts/build_data.py parts → timeline.json 병합
scripts/make_icons.py icon.svg → icon-192/512/maskable-512 PNG 생성
tests/validate_data.py 데이터 검증 (정렬·중복·빈 필드·태그 일관성)
tests/e2e_test.py     Playwright E2E (데스크톱·모바일·필터·검색·암기·모달)
tests/pwa_test.py     Playwright PWA 점검 (매니페스트·아이콘·서비스 워커·설치 가능성)
sw.js, manifest.webmanifest           오프라인·홈 화면 설치
icon.svg, icon-*.png                  앱 아이콘 (maskable 포함)
```

## 홈 화면 설치(PWA)

안드로이드 크롬이 설치 안내를 띄우려면 192·512 PNG 아이콘이 필요합니다. 아이콘은 `icon.svg` 에서 만듭니다.

```bash
python3 scripts/make_icons.py     # icon-192.png, icon-512.png, icon-maskable-512.png
python3 tests/pwa_test.py         # 매니페스트·아이콘·서비스 워커·설치 가능성 점검
```

- `icon-maskable-512.png` 는 배경을 끝까지 채우고 그림을 80% 로 줄여 안드로이드 적응형 아이콘의 안전 영역 안에 넣었습니다.
- 앱은 `beforeinstallprompt` 를 가로채지 않습니다(`preventDefault()` 없음). 그래서 설치 조건을 갖추면 안드로이드 크롬이 스스로 뜨는 **앱 설치** 안내(설치 배너·메뉴의 '앱 설치')를 보여 줍니다.

## 데이터 고치기

사건은 `data/parts/` 의 시대 파일에 넣고 다시 합칩니다.

```bash
python3 scripts/build_data.py     # data/timeline.json 생성
python3 tests/validate_data.py    # 정렬·중복·빈 필드·태그 검사
```

한 사건의 형식:

```json
{
  "id": "kr-hunminjeongeum",
  "side": "kr",
  "era": "joseon",
  "year": 1443,
  "displayYear": "1443",
  "period": "조선 전기",
  "title": "훈민정음 창제",
  "summary": "세종이 백성이 쉽게 글을 익히도록 새 문자를 만들었다.",
  "examTags": ["수능", "공무원"],
  "frequency": "핵심빈출",
  "examPoint": "창제 1443년, 반포 1446년을 구분하는 문제가 매년 나온다.",
  "keywords": ["훈민정음", "세종", "창제"],
  "people": ["세종"]
}
```

- `side` 는 `kr`(한국사) 또는 `world`(세계사), `era` 는 `data/parts/00-eras.json` 의 id 입니다.
- `frequency` 는 `핵심빈출` · `기출` · `참고`. 태그가 있으면 `핵심빈출` 이나 `기출` 이어야 합니다(검증 스크립트가 확인).
- 같은 해 사건의 순서는 파일 안 배열 순서를 따릅니다.

## 두 시간축을 맞추는 방법

`app.js` 의 `buildRows()` 는 시대마다 한국사·세계사 목록을 정렬(sequence alignment)해 한 줄씩 짝지어 놓습니다. 두 사건의 연도 차가 80년 이내면 같은 줄에 놓고, 그보다 멀면 각자 줄을 차지합니다. 한쪽만 내보내는 이동은 연도 순서를 지킬 때만 허용해, 두 열이 언제나 시간순으로 읽히게 합니다.

## 테스트

```bash
pip install playwright && playwright install chromium
python3 tests/e2e_test.py
python3 tests/pwa_test.py
```

데스크톱 1280×800과 모바일 390×844에서 2열 동시 배치, 시험 필터, 검색, 암기 모드, 상세 모달, 북마크 유지, 시대 점프를 확인하고 console error·pageerror 0건을 검사합니다. 마지막에 `downloads/k-world-timeline-desktop.png` 와 `downloads/k-world-timeline-mobile.png` 를 남깁니다.

## 연도에 대하여

통설을 따랐고, 여러 설이 있는 사건은 대표 연도를 적었습니다. 창제(1443)와 반포(1446)처럼 시험에서 구분하는 연도는 나눠 두었습니다. 시험 대비용 정리이므로 세부 연도는 교과서·기출 해설로 한 번 더 확인하세요.

## 라이선스

MIT License. 자세한 내용은 [LICENSE](LICENSE)를 보세요.
