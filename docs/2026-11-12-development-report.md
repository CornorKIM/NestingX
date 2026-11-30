# 개발리포트 — Fusion 네스팅 애드인 (가칭 "NestKit")

작성일: 2026-11-12 · 작성 단계: 설계 완료, 구현 착수 전

## 1. 프로젝트 배경과 목표

Autodesk Fusion에서 2D 네스팅(판재 자동 배치)을 쓰려면 유료 확장(Manufacturing Extension, 연 $1,465)을 구독해야 한다. 무료 대안인 Deepnest는 Fusion 밖의 독립 프로그램이라 DXF 내보내기/불러오기 왕복이 필요하고, 수년간 유지보수가 정체되어 있다. Fusion 애드인 형태의 무료 FuseNest는 기능이 제한적이고 역시 관리되지 않는다.

**목표**: Deepnest 수준의 true-shape 네스팅을 Fusion 안에서 완결되는 워크플로우(파트 선택 → 자동 배치 → Stock 바디 생성)로 제공하는 판매용 애드인을 개발한다. 툴패스 생성은 범위 밖(사용자가 Fusion Manufacture에서 수행).

- 대상: CNC 라우터·레이저 사용 Fusion 사용자 (취미, 공방, 중소 제조)
- 플랫폼: Windows + Mac
- 성능 목표: 파트 ~50개, 60초 내 실용 수율
- 1차 버전 필수 기능: 공구 지름+간격 반영, 회전 배치, 구멍 안 배치, 복수 시트 크기, 파트 수량 지정

## 2. 시장 조사 — 가격 대조

(2026-11 조사. 산업용 제품은 견적제라 제3자 자료 기반 추정치 포함)

| 제품 | 형태 | 가격 | 평가 |
|---|---|---|---|
| **Fusion Manufacturing Extension** | Fusion 확장 구독 | **연 $1,465** (구 $1,600에서 인하, Nesting 기능 통합) | 직접 대체 대상. 기본 구독(연 $680)까지 합치면 연 $2,145 |
| Deepnest | 무료 오픈소스 (독립 실행) | $0 | 강력하나 Fusion 밖 왕복, 유지보수 정체 |
| FuseNest | 무료 오픈소스 Fusion 애드인 | $0 | SVGNest 기반, 구멍 안 배치·공구 오프셋·Stock 생성 없음, 방치 |
| SigmaNEST | 산업용 (견적) | 약 $3,300/년 추정 | 판금 공장용, 과잉 사양 |
| ProNest (Hypertherm) | 산업용 (견적) | LT 약 $30/월부터 | 플라즈마 중심, Fusion 연동 없음 |
| MyNesting | 클라우드 | 파일당 $7.5 / 약 $49/월 | CAD 연동 없음 |

**결론 — 시장 공백**: "무료지만 불편·방치"와 "연 $1,465 공식 확장" 사이, *Fusion 안에서 완결되는 중저가 네스팅*이 비어 있다.

### 가격 전략

- **추천: 연 구독 $149 + 일시불 $299 병행, 14일 무료 체험**
  - 공식 확장 대비 약 1/10 — "확장 1년 값으로 10년" 메시지
  - 취미/공방층의 구독 거부감을 일시불 옵션으로 흡수
- 판매 채널: Autodesk App Store(노출·신뢰) + 자체 판매(수수료 절감) 병행
- 피할 가격대: $500 이상 — 공식 확장 월구독을 필요한 달만 쓰는 선택지와 경쟁하게 됨

## 3. 경쟁 대비 강점

1. **Fusion 내 완결** — 파트 선택→배치→Stock 생성→바로 CAM. Deepnest의 DXF 왕복 제거.
2. **True-shape + 구멍 안 배치** — 사각형 기반 네스팅 대비 수율 수 %p 우위. 재료비로 직접 환산되는 가치.
3. **공구 지름 네이티브 반영** — 유효 간격 = 공구 지름 + 추가 간격. 가공 현실을 아는 설계.
4. **가격** — 공식 확장의 1/10.
5. **활발한 유지보수** — 무료 대안들의 방치 상태 자체가 차별점.

## 4. 기술 결정 요약

| 결정 | 선택 | 근거 |
|---|---|---|
| 스택 | **전부 Python** (애드인+엔진) | 목표 규모(~50개/60초)에 충분. 배포 최단순(폴더 복사). Win/Mac은 pyclipper 휠 2종 동봉으로 해결 |
| 기각 대안 | C++ 엔진 혼합 / 전부 C++ | 2-플랫폼 네이티브 빌드 부담, 개발 기간 증가. 현 규모에 과잉 |
| 미래 확장 | 엔진을 JSON 데이터 계약 + 별도 프로세스로 분리 | 추후 C++ 엔진으로 "같은 JSON을 받는 바이너리"로 교체 가능. 빌드 스크립트에 네이티브 단계만 추가하면 되는 구조로 준비 |
| 알고리즘 | NFP + 유전 알고리즘 (Deepnest 계열) | 검증된 방식. 구멍 안 배치까지 포괄 |
| UI | HTML 팔레트 (무프레임워크) | 실시간 미리보기 제공 + 유지 비용 최소 |

상세 설계는 [기능명세서](superpowers/specs/2026-11-12-fusion-nesting-addin-design.md) 참조.

## 5. 개발 계획 (비중: 엔진 60 / 애드인 20 / UI 20)

| 마일스톤 | 내용 | 완료 기준 |
|---|---|---|
| **M1 엔진 코어** (비중 최대) | geometry → offset → NFP → placement → GA. 성질 검증 체커 먼저 구축, TDD | 벤치마크 파트셋 50개를 60초 내 배치, 체커 4항목(겹침 없음·시트 내부·간격 보장·구멍 내부) 전부 통과, Deepnest 대비 수율 비교표 확보 |
| **M2 Fusion 연동** | 파트 추출(바디/스케치), DXF/SVG 임포트, 결과 적용(Stock+배치), 엔진 프로세스 연결 | Fusion에서 시나리오(§명세서 3절) 전 과정 수동 통과, Win/Mac |
| **M3 UI** | 팔레트 화면, 실시간 캔버스, 설정 저장 | 브라우저 단독 모드 + Fusion 내 동작 |
| **M4 패키징·베타** | 빌드 스크립트(의존성 동봉), 로깅, 오류 메시지 정비, 베타 배포 | 깨끗한 PC에 폴더 복사만으로 동작. App Store 심사 요건 점검 |

각 마일스톤 내 작업 순서와 상세 태스크는 스펙 승인 후 구현 계획 문서로 별도 작성한다.

## 6. 리스크와 대응

| 리스크 | 영향 | 대응 |
|---|---|---|
| NFP 구현 난이도 (오목 다각형·구멍 케이스) | 일정 지연 | Minkowski 기반(pyclipper)으로 단순화. 성질 검증 체커로 오류 조기 탄로. Deepnest(MIT) 알고리즘 참조 |
| Python 성능 부족 | 수율/시간 목표 미달 | NFP 캐시 + 멀티프로세싱 우선. 최후엔 엔진만 C++ 교체 (데이터 계약 유지로 교체 비용 최소화) |
| Fusion API 변경/업데이트 | 애드인 파손 | API 의존 코드를 3개 모듈(extract/emit/진입점)로 격리. Fusion 베타 채널에서 사전 테스트 |
| pyclipper 휠과 Fusion 내장 Python 버전 불일치 | 설치 실패 | 빌드 스크립트가 대상 Python 버전별 휠 동봉. Fusion 업데이트 시 추적 항목으로 관리 |
| App Store 심사 지연/반려 | 출시 지연 | 자체 판매 채널을 먼저 열어 베타 수익화. 심사 요건(서명 등)을 M4에서 선점검 |
| 라이선스 | 법적 문제 | Deepnest/SVGNest는 MIT — 알고리즘 참조·포팅 허용. 동봉 라이브러리(pyclipper BSL/BSD 계열, ezdxf MIT) 고지문 포함 |

## 7. 현재 상태와 다음 단계

- **완료**: 요구사항 확정, 아키텍처·컴포넌트·데이터 흐름·오류 처리·테스트 전략 설계, 시장·가격 조사, 기능명세서 작성
- **다음**: ① 기능명세서 검토·승인 → ② 구현 계획(태스크 단위) 작성 → ③ git 저장소 초기화 후 M1 엔진 코어부터 TDD로 구현 착수

### 조사 출처

- [Autodesk 구독 유형 공지 (가격 개편)](https://www.autodesk.com/products/fusion-360/blog/fusion-subscription-types/)
- [Autodesk Nesting & Fabrication Extension](https://www-int.autodesk.com/products/fusion-360/nesting-fabrication-extension)
- [Autodesk UK 가격 페이지](https://www-int.autodesk.com/uk/products/fusion-360/nesting-fabrication-extension)
- [네스팅 소프트웨어 비교 (eziil, 제3자)](https://eziil.com/best-nesting-software-for-laser-cutting)
- [Hypertherm ProNest](https://www.hypertherm.com/learn/about-our-products/pronest-nesting-software/)
- [FuseNest (GitHub)](https://github.com/phossystems/FuseNest/blob/master/README.md)
