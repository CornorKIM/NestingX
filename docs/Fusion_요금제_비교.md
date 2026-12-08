# Fusion 새 요금제와 NestKit (2026-12-08 조사)

Autodesk가 **2027-01-28**부터 Fusion을 네 가지 요금제로 나눈다: Starter(무료) · Standard · Professional · Enterprise.
위 등급은 아래 등급의 기능을 모두 포함한다.

> 주의: Autodesk 공식 페이지는 자동 조회가 막혀 직접 읽지 못했다. 아래는 Autodesk 블로그·지원 문서를 인용한 외부 기사들을 모은 것이다.
> 가격은 Autodesk 추정치(미국, 연간)이며 나라마다 다르다. 표의 "미발표"는 찾은 자료에 나오지 않았다는 뜻이다. 결정 전 Autodesk의 "Compare Fusion plans" 페이지로 다시 확인할 것.

## 1. 요금제 비교

| 항목 | Starter (지금의 개인용) | Standard | Professional | Enterprise |
|---|---|---|---|---|
| 가격 (연, 미국 추정) | 무료 | $680 | $1,150 | $2,250 |
| 상업적 사용 | **불가** (취미, 연 수익 $1,000 미만) | 가능 | 가능 | 가능 |
| 편집 가능한 문서 | 동시에 10개 | 제한 없음 (현재 상용 기준) | 제한 없음 | 제한 없음 |
| 3D 설계·조립 | 기본 | 핵심 CAD·조립·도면·렌더링 | + 설계 자동화 | + 생성형 설계 |
| CAM | 제한된 2.5·3축 | 2.5·3축 밀링, 선반 | + 3+2축, 턴밀 | + 5축, 고급 검사 |
| **Fusion 자체 네스팅** | 없음 | **없음** | **포함** (여러 장 네스팅) | 포함 |
| 시뮬레이션 | 없음 | 미발표 | 포함 | 포함 (고급) |
| 데이터 관리 | 기본 (다른 등급과 협업 불가) | 기본 | + 엔지니어링 BOM, 팀 관리 | + 제품 데이터 관리, BOM, Fusion Manage |
| 스크립트·추가 기능(API) | 가능 (2020 공지 기준) | 가능 | 가능 | 가능 |
| AI 기능 | 등급마다 사용량 포함 (자세한 양 미발표) | 〃 | 〃 | 〃 |
| **NestKit** | 사용 가능 (취미 고객) | 사용 가능 — 자체 네스팅이 없는 등급 | 사용 가능 — 자체 네스팅과 경쟁 | 사용 가능 |

지금 쓰는 사람들은 이렇게 옮겨 간다.

| 지금 | 2027-01-28 이후 |
|---|---|
| 개인용 (무료) | Starter (기능 그대로) |
| 월 구독 | 첫 갱신 때 Standard (일부 기능은 Professional로 빠짐) |
| 연 구독을 2027-01-27까지 구매·갱신 | Professional 기능을 $680에 2년 고정 (끊기지 않아야 함) |
| Design Extension | Professional |
| Manufacturing·Simulation Extension | Enterprise |
| Fusion for Manufacturing·Design (연) | Enterprise 기능을 $2,040에 2년 고정 |

## 2. 무료(Starter·개인용)에서 NestKit 기능

NestKit 코드가 쓰는 Fusion 기능을 확인했다. 기본 모델링 API와 CAM 셋업만 쓰고, Fusion의 내보내기·판금·자체 네스팅·새 문서 만들기는 쓰지 않는다.

| NestKit 기능 | Fusion에서 쓰는 것 | Starter에서 |
|---|---|---|
| 패널 화면 | 팔레트(HTML 창) | 됨 |
| 바디·면·스케치·컴포넌트 가져오기 | 바디·스케치 읽기 | 됨 |
| DXF·SVG 가져오기 | 없음 (NestKit이 직접 읽음) | 됨 |
| 네스팅 계산 | 없음 (Fusion 밖에서 계산) | 됨 |
| 결과 적용 (바디 복사·배치, 원판, 파트 번호 스케치) | 컴포넌트·바디 복사·스케치 | 됨 |
| 포켓 파기 | 돌출 잘라내기 | 됨 |
| 공통선 절단 스케치 | 스케치 | 됨 |
| 적용 되돌리기 | 속성(attributes)·삭제 | 됨 |
| 작업 저장·불러오기 (.nestkit) | 없음 | 됨 |
| 원판별 DXF 내보내기 | 없음 (NestKit이 직접 씀) | 됨 — Fusion 내보내기 제한과 무관 |
| CAM 셋업 만들기 (밀링·스톡·원점) | Manufacture 셋업 | 됨으로 보임 — Fusion에서 확인 필요 |
| CAM 셋업 만들기 (절단: 레이저·플라즈마·워터젯) | Manufacture 절단 셋업 | **확인 필요** |

알아 둘 점
- **NestKit 자체는 무료 등급에서도 돈다.** 제한은 NestKit 다음 단계인 Fusion CAM에 있다. 개인용 CAM은 2020년부터 급속 이동이 이송 속도로 나오고 자동 공구 교환이 안 된다(외부 기사 기준, 새 Starter 문구는 미확인).
- **문서 10개 제한**은 영향이 적다. NestKit은 열려 있는 문서 하나에서 작업한다.
- **Starter는 상업적 사용이 안 된다.** 공방·제조 고객은 Standard 이상이 필요하다. NestKit 라이선스가 아니라 Fusion 약관 문제다.
- 개인용 계정의 Fusion에서 NestKit을 실제로 돌려 본 적은 없다. 특히 CAM 셋업 두 줄은 직접 확인해야 한다.

## 3. NestKit에 주는 의미

- Fusion 자체 네스팅이 **Professional($1,150) 이상**으로 들어간다. 지금은 Manufacturing Extension(따로 구매)에 있다.
- 그래서 자체 네스팅이 없는 **Starter(취미)와 Standard($680)** 사용자가 NestKit의 주 고객이 된다.
- Professional 이상 사용자에게는 자체 네스팅과 비교되는 점(열 무늬 배열, 잔재 남기기, 포켓, 공통선 절단, CAM 셋업 자동)을 내세워야 한다.

## 출처

- [Autodesk Fusion plan changes (Autodesk 지원)](https://www.autodesk.com/support/technical/article/caas/sfdcarticles/sfdcarticles/Autodesk-Fusion-plan-changes.html) — 자동 조회 막힘, 검색 요약으로만 확인
- [New Autodesk Fusion plans FAQ (Autodesk 지원)](https://www.autodesk.com/support/technical/article/caas/sfdcarticles/sfdcarticles/New-Autodesk-Fusion-plans-FAQ.html) — 〃
- [Fusion 360 Pricing 2027 (functionalcad.com, 2026-11-26)](https://functionalcad.com/fusion-360-pricing/)
- [Fusion for personal use is changing to Fusion Starter (chiptron.eu)](https://chiptron.eu/fusion-for-personal-use-is-changing-to-fusion-starter-what-does-it-mean-for-makers/)
- [Autodesk Fusion Moves to Four New Plans (acadsystems.com)](https://acadsystems.com/autodesk-fusion-new-plans-january-2027/)
- [Fusion vs. Fusion for Manufacturing 비교표 (Autodesk PDF)](https://damassets.autodesk.net/content/dam/autodesk/www/pdfs/fusion-manufacturing-extension-comparison-updated-v3.pdf)
- [Changes to Fusion for personal use (Autodesk 지원)](https://www.autodesk.com/support/technical/article/caas/sfdcarticles/sfdcarticles/Fusion-360-Free-License-Changes.html)
- [Fusion for Personal Use Changes (Autodesk 블로그, 2020)](https://www.autodesk.com/products/fusion-360/blog/changes-to-fusion-360-for-personal-use/)
