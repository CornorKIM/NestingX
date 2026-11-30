# Fusion API 사용자 설명서 요약 + NestKit 점검

2026-11-20 · 원문: [Fusion API User's Manual](https://help.autodesk.com/view/fusion360/KOR/?guid=GUID-C1545D80-D804-4CF3-886D-9B5C54B2D7A2) (45개 페이지 전부)

- 1부는 NestKit 코드와 문서가 어긋나는 점을 중요한 순서대로 정리했습니다.
- 2부는 페이지별 요약이고, 각 묶음의 끝에 "NestKit 관련" 절이 있습니다.
- 실제 Fusion에서 시험해 본 것은 없습니다. 문서와 코드를 비교한 결과입니다.

## 1부. NestKit 점검 결과 (중요한 순서)

### 바로 고칠 만한 것
1. **판금(구부린 부품)을 잘못 읽음**: 기준면을 가장 큰 평면(`nestfusion/bridge.py:268-273`)으로 잡고, 두께를 그 면 방향의 높이(`bridge.py:297-299`)로 잽니다. 그래서 ㄱ·ㄷ자 브래킷은 날개 하나만 윤곽으로 잡히고, 2mm 판이 50mm처럼 읽힐 수 있습니다. 판금 바디는 `isSheetMetal`로 구별하고 **전개도(flat pattern)**를 입력으로 써야 합니다.
2. **작업공간 전환 때 팔레트가 사라질 수 있음**: 문서에 CAM이 없으면 `_cam()`이 Manufacture 작업공간으로 갔다가 돌아옵니다(`bridge.py:651-655`). 문서에 따르면 작업공간이 바뀌면 팔레트가 전부 지워집니다.
3. **애드인을 다시 실행해도 `nestlicense`가 새 코드로 바뀌지 않음**: 모듈을 새로 불러올 목록(`fusion_addin/NestKit.py:9`)에 `nestlicense`가 없습니다.
4. **팔레트가 곧 지원이 끝나는 옛 브라우저(CEF)를 씀**: `palettes.add`(`nestfusion/addin.py:117`)에 `useNewWebBrowser=True`가 없습니다. 바꾼 뒤에는 파일 올리기를 다시 시험해야 합니다.
5. **Assembly 설계에서는 적용이 알 수 없는 오류로 실패할 것으로 보임**: Part 설계인지만 확인합니다(`bridge.py:357-364`).

### 알아 둘 위험
- **실행 중인 다른 명령을 확인하지 않음**: 적용이나 되돌리기 전에 다른 명령이 실행 중인지 확인하지 않습니다. 문서는 먼저 `SelectCommand`로 그 명령을 끝내라고 권합니다.
- **180초 시간 초과 후에도 적용이 계속됨**: 화면에는 오류가 뜨는데 실제로는 바디와 셋업이 만들어질 수 있습니다(`bridge.py:67-92`).
- **포켓 면이 아래로 갈 수 있음**: 포켓이나 카운터보어가 있으면 반대쪽 면이 더 넓어서 기준면이 됩니다. 그러면 포켓이 아래를 향합니다.
- **막힌 포켓 입구를 관통 구멍으로 읽을 수 있음**: 그러면 그 위에 다른 파트를 배치할 수 있습니다(`bridge.py:286-291`).
- **하위 어셈블리를 선택하면 그 안의 바디를 건너뜀**: 경고도 없습니다(`bridge.py:163-164`).
- **되돌리기가 다른 적용 결과를 지울 수 있음**: 셋업 이름이 `NestKit {원판}`이라 겹칠 수 있고, 되돌리기는 이름으로 셋업을 지웁니다(`bridge.py:622-633`, `750`).
- **시작 도중 실패하면 정리가 안 됨**: `start()`가 중간에 실패하거나 `stop()`의 앞부분이 실패하면 서버와 이벤트가 정리되지 않습니다(`addin.py:64-109`, `123-152`).
- **Ctrl+Z 한 번으로 적용 전체를 되돌릴 수 없음**: 명령 밖에서 실행하기 때문입니다. NestKit의 [되돌리기] 버튼이 일부 대신합니다.

### 써 볼 만한 기능
- **커스텀 그래픽**: 바디를 만들기 전에 3D 화면에 배치를 미리 보여 줄 수 있습니다(`customGraphicsGroups`, `addBRepBody`).
- **CAM**: 포켓 인식(`PocketRecognitionSelection`), 구멍 묶기(`RecognizedHoleGroup`), 윤곽 선택(`FaceContourSelection`), 공구 라이브러리 조회, 툴패스 생성·포스트 출력.
- **Fusion 자체 Arrange(2D 배치)와 비교**: Arrange는 아직 미리보기 API이고 알려진 버그가 5개 있습니다. 불규칙한 원판, 결 방향, 채우기 파트는 Arrange에만 있습니다. CAM 셋업, 공통선 절단, 잔재, DXF/SVG 입력은 NestKit에만 있습니다.

### 이미 제대로 하고 있는 것
- mm↔cm, 도↔라디안 변환
- Fusion API 호출을 메인 스레드로 보내는 방식
- 이벤트 핸들러를 살려 두는 방식
- 프록시를 원래 객체로 바꾸는 처리
- CAM 선택 파라미터 설정
- 아이콘 파일 이름

---

## 2부. 페이지별 요약

### Fusion API 사용자 매뉴얼 요약 A — 기본 개념·스크립트/애드인·언어별 차이·단위

대상 페이지: BasicConcepts, WritingDebugging(스크립트·애드인 만들기), PythonSpecific, PythonTemplate, CPPSpecific, TypeScriptSpecific, Units.
마지막 절 "NestKit 관련"은 프로젝트 코드(`nestfusion/`, `fusion_addin/`)를 직접 읽고 대조한 결과다.

---

#### 1. Basic API Concepts (BasicConcepts_UM)

**객체 모델**
- API는 객체 지향이다. UI의 대상과 1:1 대응하는 객체가 많다 (예: 돌출 = `ExtrudeFeature`). 만들기·이름 바꾸기·억제·삭제·스케치 편집을 UI처럼 할 수 있다.
- "API 전용" 객체도 있다. 예: 모델 형상 전체 조회, 새 명령을 만들어 UI에 추가.
- 객체는 계층 구조(Object Model)로 접근한다. 최상위 `Application` → `Documents` → `Document` → 제품(`Design`, CAM 등).
- `Design`에는 최상위 컴포넌트 하나(`rootComponent`)가 있다. 스케치·피처·작업 형상·하위 컴포넌트는 모두 루트 컴포넌트에서 접근한다.
- 원하는 객체를 찾을 때는 "누가 이걸 소유하나"를 생각하면 된다 (스케치 선 → 스케치 → 컴포넌트). 브라우저 트리 구조와 대체로 같다.

**모든 객체의 공통 기능**
- `objectType`: 객체 타입 문자열.
- `classType()`: 클래스 이름을 돌려주는 정적 함수. `objectType`과 비교해 타입 확인.
- `isValid`: 참조가 아직 유효한지 (삭제·무효화되지 않았는지).

**정적 함수 / 임시(transient) 객체**
- 소유자가 없는 임시 객체는 클래스에서 바로 만든다. 예: `adsk.core.ObjectCollection.create()`, `Point3D.create()`, `ValueInput.createByReal()`.

**컬렉션(Collection)**
- 모든 컬렉션은 `count`와 `item(index)`를 지원한다. 인덱스는 0부터 `count-1`까지.
- 많은 컬렉션이 `itemByName`, `itemById`도 지원한다.
- 새 객체 생성도 컬렉션의 `add...` 메서드로 한다. 예: `sketchCurves.sketchCircles.addByCenterRadius(Point3D, 반지름)`, `sketchLines.addByTwoPoints(p1, p2)`, `SketchArcs.addByCenterStartSweep / addByThreePoints / addFillet`.

**리스트(List)**
- 컬렉션과 비슷하지만 `add` 메서드가 없다. 예: 사각형 생성 시 4개 선을 담은 `SketchLineList`를 돌려준다.

**입력 객체(Input Object)**
- 명령 대화상자의 API판이다. `createInput(...)`으로 만들고, 필수 값은 인자로 준다. 나머지 옵션을 설정한 뒤 컬렉션의 `add(input)`을 부른다 (= 대화상자의 OK).
- 예: `revolves.createInput(prof, axis, FeatureOperations.NewBodyFeatureOperation)` → `setAngleExtent(False, ValueInput.createByReal(2*pi))` → `revolves.add(revInput)`.

**ValueInput**
- 파라미터가 만들어지는 값은 `ValueInput`으로 넘긴다. `createByReal` 또는 `createByString`.
- 실수(real)는 항상 데이터베이스 단위: **길이 cm, 각도 라디안**.
- 문자열은 기본적으로 **문서 기본 단위**로 해석된다 ("5" → 인치 문서면 5 in). "15 mm"처럼 단위를 붙이면 그 단위. "d0 / 2" 같은 식·파라미터 참조도 가능.

**정의 객체(Definition Object)**
- 기존 피처를 편집할 때 쓴다. 입력 객체에서 `ValueInput`을 받던 속성이 여기서는 읽기 전용이고 `Parameter`를 돌려준다.

---

#### 2. Creating a Script or Add-In (WritingDebugging_UM)

**만들기·편집·실행 기본 절차**
- 유틸리티 탭 > Scripts and Add-Ins 명령. 새 대화상자에서는 "+" > "Create script or add-in". 옛 대화상자는 "Create" 버튼 (환경설정으로 옛 대화상자로 되돌릴 수 있다).
- Python 편집기는 VS Code. 처음 편집할 때 설치를 안내하고, 처음 실행 시 Python 확장을 자동 설치한다.
- 옛 대화상자의 "Run" 드롭다운의 "Debug"는 "Edit"와 같다 (쓸 이유 없음).
- 스크립트 실행 시 대화상자가 바로 닫힌다. 애드인 시작 시에는 대화상자가 열린 채로 남는다.

**새 스크립트/애드인 대화상자 항목**
- 언어(Python/C++), Run on Startup(애드인 전용), 이름(폴더명·코드 파일명이 됨), 설명, 작성자, 버전(애드인, 임의 문자열), 대상 OS, 폴더 위치.
- 다른 위치를 고르면 링크가 만들어져 Fusion이 기억한다.

**자동 검색 폴더 (Fusion 시작 시)**
- 스크립트 기본: Windows `%APPDATA%\Autodesk\Autodesk Fusion 360\API\Scripts` (옛 문단은 `Autodesk Fusion\API\Scripts`로 표기).
- 애드인 기본: Windows `%APPDATA%\Autodesk\Autodesk Fusion 360\API\AddIns`. Mac은 `~/Library/Application Support/Autodesk/Autodesk Fusion 360/API/AddIns`.
- 환경설정(General > API)으로 기본 경로를 바꿔도 원래 기본 경로는 계속 검색된다. 사용자 지정 경로에서는 그 아래 "Scripts", "AddIns" 폴더를 찾는다.
- App Store 앱: `%APPDATA%\Autodesk\ApplicationPlugins` — `.bundle` 폴더 + `PackageContents.xml` 필요.
- App Store가 아닌 설치 프로그램용: `%APPDATA%\Autodesk\FusionAddins` — 일반 폴더 구조(애드인 이름 폴더), `.bundle` 불필요.
- 그 밖의 위치는 "+" > "Script or add-in from device"로 링크. Unlink는 폴더를 지우지 않는다.
- 다른 PC에 배포할 때는 위 기본 위치에 복사해야 자동으로 찾는다.
- 제거: 설치 프로그램이 있으면 그 제거 도구로, 없으면 폴더 삭제.

**대화상자 기능**
- 목록·검색·필터(Favorites, Add-ins, Running 등 조합), 스크립트 실행, 애드인 시작/중지/실행 중 표시, 자동 시작 지정, 폴더 열기, 코드 편집기 열기, 링크/언링크.
- 실행 열 아이콘 4종: 스크립트(정지/실행 중), 애드인(정지/실행 중). 클릭으로 시작·중지.

**파일 구성**
- 이름 폴더 안에 코드 파일(.py)과 `.manifest`. 아이콘 등 부속 파일도 이 폴더에 넣어 폴더 복사만으로 설치되게 한다.
- 이름은 매니페스트가 아니라 **폴더명과 파일명**으로 정해진다. 이름을 바꾸려면 폴더·파일 이름을 바꾼다.

**매니페스트(.manifest, JSON)**
- `autodeskProduct`: 새 형식은 "Fusion" (옛 형식 "Fusion360").
- `type`: "addin" 또는 "script".
- `id`: 사용되지 않음 (비워도 됨). 옛 문단은 복사 시 새 GUID로 바꾸라고 권장.
- `author`, `description`(언어 코드별 객체, ""가 기본; 한국어 1042), `version`(임의 문자열).
- `runOnStartup`: 기본 false. **개발·디버깅 중에는 false**, 완성 후 보통 true.
- `supportedOS`: "windows", "mac", "windows|mac". 다른 OS에서는 목록에도 안 보이고 시작 시 로드도 안 한다.
- `editEnabled`, `iconFilename`: 새 템플릿 예시에 포함.
- C++ 전용: `sourcewindows`, `sourcemac` (Edit 시 열 프로젝트 파일).

**코드 구조**
- 스크립트: `run(context)`만. 끝나면 Fusion이 언로드한다.
- 애드인: `run(context)` + `stop(context)`. `stop`은 사용자가 중지하거나 Fusion 종료 시 호출된다. 여기서 만든 UI를 정리한다.
- `context`는 Python에서 dict, C++에서 JSON 문자열.
  - run: `IsApplicationStartup` (true = Fusion 시작 시 자동 로드, false = 사용자가 대화상자에서 시작).
  - stop: `IsApplicationClosing` (true = Fusion 종료, false = 사용자가 중지).
- 새 템플릿은 모듈 전역에 `app = adsk.core.Application.get()`, `ui = app.userInterface`를 두고, 예외는 `app.log(f'Failed:\n{traceback.format_exc()}')`로 TEXT COMMANDS 창에 쓴다.

**스크립트 vs 애드인**
- API는 같다. 차이는 실행 방식과 수명뿐.
- 애드인은 Fusion 세션 내내 살아 있으므로 UI 버튼 추가, 명령(Command), 이벤트 구독에 적합하다.

---

#### 3. Python Specific Issues (PythonSpecific_UM)

**애드인 생성·디버깅**
- Create에서 Python을 고르면 바로 실행 가능한 애드인 템플릿이 생긴다.
- VS Code 디버깅에는 `ms-python.python` 확장이 필요(첫 실행 시 자동 설치). Scripts and Add-Ins > Edit로 연다.
- 중단점 → Run > Start Debugging(F5). Continue / Step over / Step into / Step out 지원. **Restart는 Fusion에서 동작하지 않는다.** 끝나면 Disconnect.
- 애드인 디버깅 전: 이미 실행 중이면 대화상자에서 **Stop** 해야 한다. 개발 중에는 Run on Startup을 끈다.
- 디버깅 시작 → `run` 실행 후 끝난 것처럼 보이지만 애드인은 이벤트를 기다리며 살아 있다. Fusion에서 명령을 실행하면 이벤트 핸들러 중단점에 걸린다.
- 대화상자에서 Stop → `stop` 호출 (중단점 가능). 디버거를 강제로 끊으면 `stop` 없이 멈추지만 애드인은 Fusion 안에서 계속 실행 중이다. 다시 디버깅을 시작하면 Fusion이 먼저 `stop`을 부른다.

**참조(out) 인자**
- Python에는 out 인자가 없다. 반환값은 튜플: **첫 값 = 문서상 반환값**, 이어서 out 인자들이 순서대로.
- 예: `(retVal, x, y, z) = point.getData()`.

**컬렉션과 배열**
- 컬렉션은 `for item in col`, `len(col)`, `col[i]`, 음수 인덱스·슬라이스(`col[:2]`, `col[-2:]`, `col[1:4]`, 결과는 list)를 지원한다.
- 입력 "배열"에는 list/tuple을 넘기면 된다. 반환 "배열"은 list가 아니라 `vector` 객체: 순회는 되지만 `append` 등은 안 된다 → `list(vec)`로 변환.

**객체 타입**
- `type(obj) is adsk.fusion.SketchLine`: 정확한 타입만 맞음. 상속 관계 확인은 `isinstance(obj, adsk.fusion.SketchEntity)`.
- `Xxx.cast(obj)`: 맞는 타입이면 그 객체, 아니면 **None**. 선택(`Selection.entity`는 `Base`로 타이핑) 처리에 유용.

**객체 동일성**
- 같은 Fusion 객체인지는 **`==`**로 비교한다. **`is`는 쓸 수 없다.**

**코드 힌트**
- `app.activeProduct`는 `Product`로 타이핑되어 힌트가 부족하다.
- 타입 힌트(`des: adsk.fusion.Design = app.activeProduct`)는 실행 시 검증이 없다 → Manufacture 작업공간이면 CAM 객체가 들어가 나중에 실패.
- `adsk.fusion.Design.cast(app.activeProduct)`는 디자인이 아니면 None을 돌려준다.

**추가 Python 모듈**
- Fusion Python에는 표준 라이브러리만 있다.
- 권장: `sys.path`를 건드리거나 설치하지 말고, 스크립트 폴더(또는 하위 폴더)에 모듈 사본을 두고 **상대 import** (`from .Modules import xlrd`).

**기타 — 메인 스레드**
- Python은 Fusion 프로세스의 **메인 스레드**에서 돈다. 실행 중에는 Fusion이 메시지를 처리하지 못해 멈춘 것처럼 보이고, 화면 갱신도 끝날 때까지 안 된다.
- `adsk.doEvents()`: 잠시 멈추고 쌓인 메시지(화면 갱신·카메라 등)를 처리하게 한다. 진행 상황을 보여 주거나 카메라 조작 시 필요. 대신 전체 속도는 느려진다.

---

#### 4. Using the Python Add-in Template (PythonTemplate_UM)

**옛 템플릿 vs 새 템플릿**
- 옛 템플릿: `run`/`stop`에 messageBox만 있는 최소 애드인.
- 새 템플릿: ADD-INS 패널에 명령 3개 — Command Dialog Sample(버튼 + 대화상자 + OK 처리, 명령의 95%), Show My Palette(HTML 팔레트 표시, HTML/JS와 상호작용), Send to Palette(애드인 → 팔레트로 데이터 전송).

**폴더 구조**
- `lib/fusion360utils/` (`event_utils.py`, `general_utils.py`): 수정 불필요. `futil`로 import.
- 최상위: `config.py`, `<이름>.manifest`, `<이름>.py`. 필수 파일은 같은 이름의 .py와 .manifest 두 개.
- `<이름>.py`: `run`에서 `commands.start()`, `stop`에서 `futil.clear_handlers()` 후 `commands.stop()`. 예외는 `futil.handle_error('run'/'stop')`.
- `config.py`: 모듈 간 공유 전역 변수. `DEBUG`(True면 TEXT 창에 로그, 배포 시 False), `ADDIN_NAME`(폴더명에서), `COMPANY_NAME`(고유 ID용), `sample_palette_id`.
- `commands/` 하위 폴더 하나 = 명령 하나. `commands/__init__.py`에서 `from .x import entry as x` 후 `commands` 리스트에 추가. 각 모듈의 `start()`/`stop()`이 호출된다.
- 각 명령 폴더: `__init__.py`(비어 있음), `entry.py`(본체), `resources/`(버튼 아이콘).

**명령 정의 (entry.py)**
- `CMD_ID = f'{COMPANY_NAME}_{ADDIN_NAME}_cmdDialog'` — **Fusion 기본 명령과 다른 애드인까지 포함해 고유**해야 한다. `CMD_NAME`(표시 이름), `CMD_Description`(툴팁).
- 위치: `IS_PROMOTED`(툴바에 고정 = "Pin to Toolbar"), `WORKSPACE_ID='FusionSolidEnvironment'`, `PANEL_ID='SolidScriptsAddinsPanel'`, `COMMAND_BESIDE_ID='ScriptsManagerCommand'`.
- `start()`: `ui.commandDefinitions.addButtonDefinition(CMD_ID, CMD_NAME, CMD_Description, ICON_FOLDER)` → `futil.add_handler(cmd_def.commandCreated, command_created)` → `ui.workspaces.itemById(...).toolbarPanels.itemById(...)` → `panel.controls.addCommand(cmd_def, COMMAND_BESIDE_ID, False)` → `control.isPromoted = IS_PROMOTED`.

**이벤트**
- 템플릿이 감싸는 유일한 API는 이벤트다. `futil.add_handler(event, 함수)` 한 줄로 연결 (핸들러 객체 보관을 라이브러리가 대신한다).
- `command_created(args)`에서 `args.command.commandInputs`로 입력 추가 (`addTextBoxCommandInput`, `addValueInput(id, 이름, defaultLengthUnits, ValueInput.createByString('1'))`).
- 같은 함수에서 `execute`, `inputChanged`, `executePreview`, `validateInputs`, `destroy` 이벤트를 `local_handlers=local_handlers`로 연결.
- 이벤트 도움말에 "Python Using fusion360utils" 탭 예제가 있다.

**빠른 도움말**
- 팔레트 명령 지우기: config의 palette ID, `commands/__init__.py`의 import·리스트 항목, `paletteShow`/`paletteSend` 폴더 삭제.
- 명령 추가: 비슷한 명령 폴더 복사 → `__init__.py`에 import·리스트 추가 → `entry.py`의 이름·위치·동작 수정.

---

#### 5. C++ Specific Issues (CPPSpecific_UM)

- 소스 하나 + VS(.vcxproj)·Xcode(.xcodeproj) 프로젝트가 생성된다. 바이너리는 OS별로 따로 컴파일해야 한다.
- 모든 Fusion 타입은 `Ptr<T>` 스마트 포인터로 선언 (참조 관리·캐스팅 자동).
- 오류는 예외가 아니라 반환값으로: 객체 반환 함수는 실패 시 null, bool 반환 함수는 false. 상세는 `app->getLastError(&msg)` (`GenericErrors::Ok`와 비교). try/catch는 동작하지 않는다.
- 속성은 오버로드 함수: 읽기 `comp->name()`, 쓰기 `comp->name("x")` (bool 반환).
- 타입 확인: `obj->objectType() == SketchLine::classType()`. 상속 확인·캐스팅은 `Ptr<SketchCurve>(ent)`가 실패하면 null. `Ptr<Design> des = prod;`도 같은 원리.
- 이벤트: 해당 핸들러 클래스를 상속해 `notify` 구현 → 이벤트 객체의 `add(&handler)`. 핸들러 객체는 전역/멤버로 오래 살아 있어야 한다 (예시에서 전역 `_cmdCreated`, 멤버 `onExecuteHandler_`).
- 헤더: 클래스마다 .h (`Core/...`, `Fusion/...`). `Core/CoreAll.h`, `Fusion/FusionAll.h`로 한꺼번에 포함 가능 (컴파일만 느려짐). `using namespace adsk::core; adsk::fusion;`.
- 범위 for로 컬렉션 순회 가능. 같은 Fusion 객체는 같은 포인터 → `==` 비교.
- 유틸(`Core/Utils.h`): `adsk::doEvents()`, `adsk::autoTerminate()`(스크립트 자동 종료 여부 조회/설정), `adsk::terminate()`(즉시 종료).
- 디버깅(Windows): 컴파일 → 중단점 → VS "Attach to Process" (Native, `Fusion360.exe`) → 대화상자에서 Run → 명령 실행으로 중단점 도달 → Fusion에서 Stop + VS Stop Debugging. 컴파일 시 파일 잠김 오류는 애드인이 아직 실행 중이라는 뜻. 개발 중 Run on Startup 끄기.
- 디버깅(Mac): Xcode Debug > Attach to Process > "Autodesk Fusion", 이후 같은 절차, 끝나면 Detach.

---

#### 6. TypeScript Specific Issues (TypeScriptSpecific_UM)

- import: 데스크톱은 `import { adsk } from "@adsk/fusion"`, Automation API 서비스는 `"@adsk/fusion/automation"`(서비스에서 되는 부분만; 데스크톱 전용 API 사용이 편집 시 오류로 잡힘).
- 수명주기: 모듈 평가 후 export된 `run(context: string)` 호출, 중지 시 `stop` 호출 (context는 JSON 문자열). 스크립트는 run 후 바로 stop. export하지 않으면 호출만 안 되고 최상위 코드는 실행된다.
- VS Code 권장. .d.ts로 전체 IntelliSense. 실행 시 .ts는 JS로 트랜스파일, .js는 그대로 실행. 디버깅 전에 Fusion에서 먼저 Edit 해야 디버그 서버·설정이 준비된다.
- out 인자: 배열로 반환, 구조분해 (`const [ok, dir, curv] = eval.getCurvature(p)`). 반환값이 첫 요소.
- 이벤트: `notify` 메서드가 있는 객체(클래스 또는 객체 리터럴)를 `event.add(h)`, 해제는 `remove`. **애드인 중지 시 남은 핸들러는 자동 제거.** 커스텀 이벤트: `app.registerCustomEvent(id)`, `app.fireCustomEvent(id, data)`.
- 컬렉션은 `for...of` 지원, 배열 인자에 컬렉션을 바로 넘길 수 있다.
- 타입: `instanceof`(타입 좁히기 포함), `objectType`. `?.`, `!` 사용.
- 동일성: 내부 객체 캐시가 있어 `===`가 정확하다.
- 모듈: 메인 폴더 기준 상대 import만 (폴더 밖 불가). 내장: `fs`, `fs/promises`, 전역 `fetch`, 타이머, `btoa/atob`.
- 파일 시스템은 샌드박스(임시 폴더). 데스크톱에서만 절대 경로·폴더 밖 접근 가능하며 사용자가 명시적으로 허용해야 한다. 기본은 자기 루트 폴더 읽기 전용.
- WebAssembly: .wasm을 ES 모듈로 못 읽음 → wasm-bindgen glue를 로컬 모듈로, 바이너리는 `adsk.readBufferSync`. 예제 WasmComputeSample.
- Python과 같이 메인 스레드에서 실행 → `adsk.doEvents()`로 화면 갱신.

---

#### 7. Understanding Units in Fusion (Units_UM)

**API 내부(데이터베이스) 단위 — 예외 없음**
- Design: 길이 **cm**, 각도 **rad**, 질량 kg.
- CAM: 길이 **cm**, 각도 **deg**(!), 선속도 mm/min, 회전속도 rpm, 시간 s, 무게 kg, 출력 W, 유량 l/min, 면적 cm², 부피 cm³, 온도 °C.
- 예: `SketchCurve.length`는 항상 cm, `Vector3D.angleTo`는 항상 rad.
- 사용자가 바꾸는 활성 단위와 무관하다. 단위 변환은 사용자 입력·표시 때만 필요하다.

**사용자와 주고받을 때**
- 사용자는 기본 길이 단위를 고르고, 이에 따라 질량 단위도 바뀐다 (in → lb, cm → g). 사용자에게 각도는 항상 도(deg).
- 입력은 문자열: "3"(활성 단위), "3 in"(항상 인치), "3/2", "hole_depth", "hole_depth / 2" 모두 유효.

**UnitsManager (`design.unitsManager`)**
- `isValidExpression(expr, units)`, `evaluateExpression(expr, units)` → 내부 단위(cm) 실수.
- `defaultLengthUnits`: 문서 기본 길이 단위 문자열.
- `formatInternalValue(value, units, showUnits)`: 내부 값(cm)을 지정 단위 문자열로, 소수 자리수는 환경설정 따름. 단위는 "m/s/s", "m/s^2" 같은 조합도 가능 (파라미터에는 불가).

**파라미터**
- 파라미터가 생기는 값은 `ValueInput`: `createByString`(식·파라미터 참조 가능, 사용자 입력처럼 해석) 또는 `createByReal`(내부 단위 — 길이면 cm).
- 예: `DistanceExtentDefinition.create(ValueInput.createByReal(partDepth / 2))` → `extInput.setOneSideExtent(def, ExtentDirections.PositiveExtentDirection)`.
- 기존 파라미터 변경: `expression`(문자열, 대화상자와 동일) 또는 `value`(내부 단위 실수, 기존 식을 덮어씀; Fusion이 표시용 식을 만든다).

---

#### NestKit 관련

코드를 직접 읽고 위 페이지 내용과 대조했다. 경로는 저장소 루트 기준.

### 위험·불일치 (확인됨)

1. **`nestlicense`가 재시작 시 모듈 비우기 대상에서 빠짐** — `fusion_addin/NestKit.py:10`의 `_OUR_PACKAGES`는 `nestengine, nestimport, nestexport, nestfusion, demo, bench`뿐이다. 그런데 `nestfusion/addin.py:13`이 `nestlicense`를 import하고, `tools/build_addin.py:31`은 `nestlicense`를 `app/`에 함께 넣는다. 그래서 Fusion을 끄지 않고 Stop → 코드 갱신 → Run 하면 `nestlicense`만 옛 코드가 남는다 (매뉴얼: Stop/Run이 개발 반복의 기본 절차). `nestadmin`도 저장소에 있지만 빌드 대상은 아니다.

2. **`start()` 중간 실패 시 서버·커스텀 이벤트가 정리되지 않음** — `nestfusion/addin.py:64-78`에서 `MainThreadRunner`(커스텀 이벤트 등록)와 HTTP 서버 스레드를 먼저 띄운다. `_state.update(...)`는 맨 끝(`addin.py:109`)에서만 한다. 그 사이(`addButtonDefinition`, `panel.controls.addCommand` 등, `addin.py:82-98`)에서 예외가 나면 `stop()`(`addin.py:143-150`)은 `_state`에서 서버·runner를 찾지 못해 서버를 끄지 못하고 이벤트 등록도 풀지 못한다. 매뉴얼의 "stop에서 만든 것을 정리" 원칙에 어긋난다. (다음 실행은 다음 포트로 넘어가고 `bridge.py:59-62`가 이벤트를 다시 등록하므로 치명적이진 않다.) 객체를 만들 때마다 `_state`에 넣거나 try/except로 되돌리면 해결된다.

3. **메인 스레드 작업 시간 초과 시 결과가 사용자에게 잘못 보고될 수 있음** — `nestfusion/bridge.py:67-79`: 180초 안에 끝나지 않으면 `TimeoutError`("Fusion이 응답하지 않습니다")를 던진다. 하지만 작업이 이미 시작됐다면 `run_job`(`bridge.py:81-92`)이 이미 job을 꺼냈으므로 메인 스레드에서는 끝까지 실행된다. 즉 큰 적용(많은 파일 파트 돌출 + CAM 셋업, `_apply`)이 180초를 넘기면 화면에는 실패로 나오지만 모델에는 결과가 만들어진다. 매뉴얼대로 Python은 메인 스레드에서 돌아 그동안 Fusion이 멈추고, `doEvents`도 쓰지 않으므로 진행 표시도 없다.

4. **CAM WCS 단위에 대한 코드 주석이 매뉴얼과 다름** — 매뉴얼: CAM API 길이는 "예외 없이" cm. `nestfusion/camsetup.py:114-121`의 `wcs_matches`는 "`Setup.workCoordinateSystem`이 문서 단위(mm)로 돌아온다"는 관찰을 근거로 cm·mm 둘 다 맞춰 본다. 동작상 안전한 쪽(양쪽 허용)이지만, 매뉴얼과 충돌하므로 실제 값 로그(`nestkit.log`의 "박스 점 … → WCS")로 어느 쪽이 맞는지 한 번 확인해 두는 것이 좋다. 두 해석이 우연히 겹치는 경우(예: 원판 offset이 큰 경우 cm 값과 mm 값이 같아질 때) 오판 가능성이 아주 낮게 남는다.

5. **실행 핸들러가 계속 쌓임 (작은 누수)** — `nestfusion/addin.py:159-166`: 버튼을 누를 때마다 `_CommandExecute`를 `self.exec_handlers`에 추가만 하고 비우지 않는다. 참조 유지(핸들러 수명) 측면에서는 올바르지만, 템플릿처럼 `destroy`에서 비우는 처리는 없다. 실사용 영향은 미미.

### 잘 지켜진 것

- **단위(cm)**: 엔진 mm ↔ Fusion cm 변환이 일관된다. `geom.py:13,72,96,100`(`CM_TO_MM`), `bridge.py:247`(스케치 좌표 ×10), `bridge.py:299`(OBB 높이 ×10), `bridge.py:449-452`(원판 박스 /10), `bridge.py:809,896,944`(`ValueInput.createByReal`에 cm 값), `bridge.py:830-831,838,871-872,916-917`(스케치 점 /10), `camsetup.py:25-33`(`sheet_origin_cm`). 각도는 엔진에서 deg → `math.radians`(`bridge.py:867,912`, `geom.py:97`). 문자열 ValueInput을 쓰지 않아 문서 기본 단위 영향이 없다.
- **애드인 구조**: `NestKit.py`에 `run(context)`/`stop(context)`가 있고(`NestKit.py:17,27`), `stop`이 팔레트·버튼·패널·명령 정의·서버·커스텀 이벤트를 지운다(`addin.py:123-152`). 시작 시 남은 명령 정의를 먼저 지워(`addin.py:82-84`) 재실행 충돌을 막는다.
- **핸들러 수명(전역 참조)**: `_CommandCreated`는 `_state["handlers"]`(`addin.py:109-110`), `_CallHandler`는 `runner.handler`(`bridge.py:64`) → runner는 `_state`, 실행 핸들러는 `exec_handlers` 리스트에 보관된다. Python에서 핸들러가 GC되는 문제를 피한다.
- **메인 스레드 원칙**: HTTP 서버 스레드는 Fusion API를 직접 부르지 않고 `registerCustomEvent`/`fireCustomEvent`로 메인 스레드에 넘긴다(`bridge.py:52-108`).
- **타입 확인**: `Design.cast`, `BRepBody.cast` 등 `cast` 후 None 검사(`bridge.py:137-139,152-170`) — 매뉴얼 권장 방식. 활성 제품 대신 `find_product(doc.products, "DesignProductType")`을 써서 Manufacture 작업공간이 활성이어도 동작한다.
- **out 인자 튜플**: `ok, p0, p1 = ev.getParameterExtents()`, `ok2, stroke = ev.getStrokes(...)`, `ok, normal = face.evaluator.getNormalAtPoint(p)`, `getChoices()`의 `res[0..2]` — 매뉴얼 규칙(첫 값 = 반환값)과 일치(`bridge.py:240-241,279,331-332,670-673`).
- **객체 동일성**: Fusion 객체에 `is` 비교가 없다 (`is None`만). 작업공간 비교도 `prev.id != ws.id`(`bridge.py:653`).
- **컬렉션 순회**: `for prof in sk.profiles`, `for loop in face.loops` 등 Python 순회 사용 — 지원됨.
- **매니페스트**: `"autodeskProduct": "Fusion"`, `"type": "addin"`, `"supportedOS": "windows"`(Windows 전용 Python 경로 탐색과 일치), `"runOnStartup": false`(개발 중 권장값) (`fusion_addin/NestKit.manifest`). 배포 빌드만 `run_on_startup=True`로 바꾼다(`tools/build_addin.py:87-103`).
- **설치 위치**: `%APPDATA%\Autodesk\Autodesk Fusion 360\API\AddIns\NestKit`(`tools/build_addin.py:124-125`, `installer/NestKit.iss:18`) — 매뉴얼의 자동 검색 기본 폴더. (설치 프로그램 전용 폴더 `%APPDATA%\Autodesk\FusionAddins`도 매뉴얼에 있지만 현재 위치도 유효하다.)
- **추가 모듈**: pyclipper 등 외부 라이브러리를 애드인 폴더 안 `lib/`에 넣는다(`build_addin.py:107-113`) — 매뉴얼의 "로컬 사본" 권장과 같다. 다만 매뉴얼은 `sys.path` 수정 대신 상대 import를 권하는데, NestKit은 `sys.path.insert`(`NestKit.py:12-14`)를 쓴다. 다른 애드인과 같은 이름 패키지(예: 다른 버전 ezdxf)가 충돌할 수 있는 이론적 위험이 있다 (Fusion의 모든 Python 애드인은 한 인터프리터를 공유).
- **개발 재실행**: `stop`의 `finally`에서 우리 모듈을 `sys.modules`에서 지워(`NestKit.py:35-39`) Fusion 재시작 없이 Stop/Run으로 새 코드를 읽는다 (1번 누락만 고치면 됨).

### 참고 (불일치 아님)
- `run`의 `context`(`IsApplicationStartup`)를 쓰지 않는다. 시작 실패 시 Fusion 시작 중에도 messageBox가 뜬다(`NestKit.py:22-24`). 필요하면 시작 시에는 로그만 남기는 선택지가 있다.
- 오류는 `nestkit.log` 파일과 messageBox로 알린다. 템플릿은 `app.log`(TEXT COMMANDS 창)를 쓴다 — 개발 중 함께 쓰면 VS Code 없이도 보기 쉽다.


---

### Fusion API 사용자 설명서 요약 — B (형상·구조)

대상 페이지 7개: ComponentsProxies, BRepGeometry, DesignIntent, CustomFeatures, Attributes, ArrangeFeature, SelectionFilters.
마지막에 "NestKit 관련" 절에서 프로젝트 코드와 대조한 결과를 정리했다.

---

#### 1. 문서·제품·컴포넌트·오커런스·프록시 (ComponentsProxies_UM)

**Document / Product**
- Document = 데이터 패널의 항목 하나(파일 하나).
- 한 문서 안에 데이터 종류별로 Product가 따로 저장된다(설계, 툴패스 등). 서로의 참조 관계는 유지된다.
- 설계 데이터는 `Design`(Product 파생). 문서 하나에 Design은 하나뿐.
- `adsk.fusion.Design.cast(app.activeProduct)` — 설계가 아니면 null을 돌려준다.

**Component**
- 컴포넌트는 솔리드·스케치·구성 형상·스컬프트 등을 담는다.
- 모든 문서에 루트 컴포넌트가 하나 있다(`design.rootComponent`). 브라우저 맨 위 노드.
- UI에서는 "활성 컴포넌트"에 새 형상이 생긴다. 열거나 만들면 루트가 활성.
- **API는 활성 컴포넌트를 쓰지 않는다.** 접근한 Component 객체 안에 형상이 생긴다. 예: `rootComp.sketches.add(rootComp.xYConstructionPlane)`.

**Occurrence**
- 오커런스 = 컴포넌트의 인스턴스. 브라우저·화면에 보이는 것은 컴포넌트가 아니라 오커런스다(예: `Component1:1`).
- 컴포넌트는 형상을 가진다. 오커런스는 자기 형상이 없고 참조한 컴포넌트를 보여 줄 뿐.
- 컴포넌트 형상은 모델 공간 기준이며 옮기거나 구속할 수 없다. 오커런스는 위치·방향·구속을 가질 수 있다.
- 오커런스는 외관(appearance) 재정의를 따로 가질 수 있다. 컴포넌트 안 바디에 외관을 주면 모든 오커런스에 반영된다.
- 컴포넌트는 다른 컴포넌트의 오커런스를 담을 수 있다(중첩 어셈블리).
- 루트 외의 컴포넌트는 오커런스 없이 존재할 수 없다. API로 새 컴포넌트를 만들려면 오커런스를 만든다: `rootComp.occurrences.addNewComponent(Matrix3D)` → `occ.component`.
- 기존 컴포넌트의 오커런스 추가: `occurrences.addExistingComponent(comp, transform)`. 이동은 `trans.setCell(0, 3, 15.0)`처럼 행렬로(단위 cm).
- 컴포넌트를 고치면 모든 오커런스가 바뀐다. 오커런스의 위치·외관 재정의는 그 오커런스에만 적용.

**Proxy**
- 같은 컴포넌트를 참조하는 오커런스가 둘이면, 실제 면은 하나지만 어셈블리에는 두 개로 보인다. 보이는 쪽이 "프록시"다.
- 프록시는 새 형상이 아니다. 실제 개체까지의 전체 경로다(예: `Component9:1/RedFace`).
- 대화형 선택 결과는 모두 프록시다. 루트 컴포넌트 안의 형상만 프록시 없이 직접 다룬다.
- 프록시로 위치를 물으면 월드(루트) 좌표로 자동 계산된 값을 준다. 중첩 깊이와 무관.
- 프록시가 될 수 있는 객체(선택 가능한 모든 객체)는 다음을 지원한다.
  - `assemblyContext`: 경로의 최상위 오커런스.
  - `nativeObject`: 컴포넌트 안의 실제 개체.
  - `createForAssemblyContext(occurrence)`: 경로 정보를 붙여 프록시를 만들거나 기존 프록시에 경로를 덧붙인다.
- 흔한 실수: 루트에서 작업하면서 실제(native) 개체를 넘기는 것. 어느 오커런스의 것인지 모호해서 실패한다. 루트 문맥의 프록시를 넘겨야 한다.

---

#### 2. Fusion 모델 (B-Rep와 형상) (BRepGeometry_UM)

**기본 개념**
- 솔리드 = 빈틈없이 닫힌 면들의 집합(B-Rep). 그래서 질량 특성 계산 등이 가능.
- B-Rep = 위상(topology, 연결 구조) + 형상(geometry, 실제 모양).
- 편집은 파라메트릭 모델에선 피처로, 직접 편집 모델에선 직접 수정으로 한다.

**위상 계층**
- `BRepBody`: 컴포넌트의 `bRepBodies` 컬렉션에서 얻는다. 컴포넌트는 바디를 0개 이상 가진다.
- `BRepLump`: 연결된 면 집합 + 내부 빈 공간. **Fusion은 바디 하나에 럼프 하나만 허용한다.** 구멍을 키워 두 조각이 되면 바디가 둘로 나뉜다.
- `BRepShell`: 연결된 면 집합. 보통 럼프 하나 = 셸 하나. 속이 빈 구(닫힌 Shell 피처)는 셸 2개. `isVoid`로 내부 빈 공간 셸인지 확인.
- `BRepFace`: 바디·럼프·셸에서 얻는다. 어디서 얻느냐에 따라 범위가 다르다(바디 = 전체, 셸 = 그 셸의 면만).
- `BRepLoop`: 면의 경계. **모든 면은 바깥 루프 1개 + 안쪽 루프 0개 이상.** `face.loops`로 얻는다.
- `BRepEdge`: 두 면을 잇는 곡선. 열린 곡면 경계의 모서리는 면 하나에만 붙는다. 면 전체 또는 루프별로 얻을 수 있다.
- `BRepVertex`: 모서리 끝점. `startVertex`/`endVertex`. 정점에서 연결된 모서리·면을 얻을 수 있다.
- `BRepCoEdge`: 면마다 고유. 루프를 따라 머리-꼬리 순서로 정렬된다.
  - 바깥 루프는 반시계, 안쪽 루프는 시계 방향(재료가 항상 왼쪽).
  - 모서리는 두 면이 공유하므로 방향이 정해지지 않는다. 방향은 코에지에서 얻는다.
  - **코에지는 3D가 아니다.** 면의 2D 매개변수 공간(u, v)에서 정의된다. 모서리 하나는 코에지를 최대 2개 준다.

**B-Rep 개체를 얻는 다른 방법**
- 피처에서: `feature.faces`. 돌출은 `startFaces`, `endFaces`, `sideFaces`.
- 선택으로: 사용자가 고르면 BRepBody/Face/Edge/Vertex가 온다.
- 연관으로: 예) 조인트가 잇는 두 개체.
- 형상 조건으로: 전체 면을 돌며 평가기로 조건 검사(예: XY에 평행하고 위를 향하는 평면).

**평가기(evaluator)와 매개변수 공간**
- 위상만으로는 모양을 알 수 없다(면 6개·모서리 12개 모델은 무수히 많다).
- 곡면은 (u, v), 곡선은 단일 매개변수. 범위는 형상마다 다르다.
  - 자르지 않은 NURBS: (0,0)~(1,1). 원통: 둘레 −π~π, 축 방향 무한. 평면: 무한(면 경계로 제한).
  - 매개변수가 균일하다고 가정하면 안 된다. NURBS의 (0.5, 0.5)가 기하 중심이 아니다.
- `SurfaceEvaluator`:
  - `getNormalAtParameter`, `getNormalAtPoint` — 법선. **항상 솔리드 바깥쪽.**
  - `getParameterAtPoint`, `getPointAtParameter` — 3D↔2D 변환.
  - `isParamOnFace` — 면 경계를 고려해 점이 실제 면 위인지(빈 곳인지) 판단.
  - `parametricRange` — 매개변수 최소·최대.
  - `getNormalsAtParameters` — 여러 점 한 번에.
- `CurveEvaluator3D` / `CurveEvaluator2D`:
  - `getEndPoints`, `getLengthAtParameter`, `getParameterAtLength`, `getParameterAtPoint`, `getPointAtParameter`, `getParameterExtents`.
  - `getStrokes` — 허용오차 안에서 곡선을 점 목록으로 근사.
- 반환값은 Python에서 튜플: `(retVal, normal) = surfEval.getNormalAtParameter(p)`.

**형상(geometry)**
- `face.geometry`, `edge.geometry`, `coEdge.geometry`는 모양에 따라 다른 타입(Plane, Cylinder, …)을 준다.
- 형상 객체에도 평가기가 있지만 **B-Rep 개체의 평가기를 쓰는 것이 좋다.** 형상 평가기는 솔리드를 몰라서 법선이 바깥을 향한다는 보장이 없다.
- Plane: `rootPoint`, `normal`. Cylinder: `axisVector`, `basePoint`, `radius`. 둘 다 무한. 경계는 루프가 정한다.
- 형상 객체는 "떼어낸 사본"이다. 원래 면과 연결이 없다. 모델이 바뀌면 `geometry`를 다시 불러야 한다. 사본을 고쳐도 면은 안 바뀐다.

**다른 표현**
- 삼각형 메시: `MeshManager`(BRepBody·BRepFace에서). 표시용 메시를 얻거나 원하는 정밀도로 새로 만들 수 있다.

---

#### 3. 설계 의도(Design Intent) 프로그래밍 (DesignIntent_UM)

**배경**
- 예전에는 한 문서에 부품·어셈블리를 섞는 "하이브리드" 하나뿐이었다. 구조가 복잡해지고 타임라인이 무거워지는 단점.

**세 가지 설계 유형**
- Hybrid: 예전 그대로. 내부·외부 컴포넌트 모두 가능. 동작 변화 없음.
- Part: 모델링만. 바디·구성 형상·스케치·피처. **다른 컴포넌트·오커런스를 가질 수 없다.**
- Assembly: 어셈블리만. 모든 부품·하위 어셈블리는 외부 참조여야 한다.

**UI 차이**
- Hybrid: 예전 툴바 그대로(ASSEMBLE 패널 포함). 기존 애드인 정상 동작.
- Assembly: ASSEMBLE 패널 대신 ASSEMBLY 탭(여러 패널). 어셈블리 명령은 이 레이아웃에 다시 추가해야 한다.
- Part: 하이브리드와 비슷하지만 ASSEMBLE 패널 대신 같은 이름의 새 패널(부품을 어셈블리에 넣는 명령 하나). **ID가 다르다.** 예전 ASSEMBLE 패널에 넣은 명령은 부품 설계에서 보이지 않는다.
- UI 구조 확인: "Write user interface to a file" 샘플.

**동작 차이(가장 문제 되는 부분)**
- Part 설계에서 **새 컴포넌트 만들기는 실패한다.** "형상 + 새 컴포넌트"를 함께 만드는 명령은 고쳐야 한다.
- Assembly 설계에서 **피처 생성 등 모델링 작업은 실패한다.**

**권장 처리**
- 명령을 어디에 둘지 정한다. 예) Part/Hybrid: `FusionSolidEnvironment` 작업공간의 `SolidCreatePanel`. Assembly: `InsertAssemblePanel`(ASSEMBLY 탭 INSERT 패널).
- `Design.designIntent` 속성으로 분기: `DesignIntentTypes.PartDesignIntentType`, `AssemblyDesignIntentType`, `HybridDesignIntentType`.
- Part → 루트 컴포넌트에 직접 형상을 만든다.
- Assembly → `occurrences.addNewExternalComponent(name, dataFolder, Matrix3D)`로 외부 컴포넌트를 만들고 그 안에 형상을 만든다.
  - 외부 컴포넌트 파일은 메모리에만 있다. 상위 어셈블리를 저장할 때 클라우드에 저장된다.
  - UI와 달리 API에선 "Edit in Place"가 필요 없다. `occ.component`에 바로 형상 추가 가능.
- Hybrid → 내부(`addNewComponent`) 또는 외부(`addNewExternalComponent`) 중 선택.
- 클라우드 폴더 선택 대화상자: `UserInterface.createCloudFolderDialog()` → `initialFolder`, `showDialog()`, `dataFolder`. 기본값은 `app.data.activeFolder`.

---

#### 4. 사용자 정의 피처(Custom Features) (CustomFeatures_UM)

**상태: 미리보기(preview).** 바뀔 수 있고 기존 프로그램이 깨질 수 있다. **미리보기 기능을 쓴 프로그램은 배포하지 말라**고 명시.

**문제의식**
- 명령으로 여러 표준 피처를 만들면 타임라인에 피처가 여러 개 생기고, 파라미터가 많고, 편집·삭제가 어렵다.
- 생성 때 계산한 특수 로직(예: 무게중심 기준)이 재계산 때는 적용되지 않는다.

**사용자 정의 피처가 주는 것**
- 형상 능력은 늘지 않는다(표준 피처 + 임시 B-Rep 그대로).
- 타임라인 그룹: 노드 하나, 자체 아이콘·이름. 삭제·억제·순서 변경·이름 변경·편집 가능. 사용자가 펼칠 수 없다.
- 사용자 정의 파라미터: 파라미터 대화상자에 피처 이름 아래 표시. 피처를 지우면 같이 지워진다.
- 의존성(dependencies): 선택한 형상. 바뀌면 Fusion이 재계산을 요청한다.
- 이름 있는 값(custom named values): 종류·방향 같은 설정 저장.
- 사용자 계산(compute): **베이스 피처·스케치·결합(Combine) 피처로만 구성된 경우만 지원.** 다른 경우는 실패할 가능성이 높다.
- 사용자 편집: 편집 명령을 따로 등록.

**구현 순서**
1. 생성 명령·편집 명령 두 개의 CommandDefinition. 편집 명령은 UI에 넣지 않고 아이콘도 필요 없다.
2. `adsk.fusion.CustomFeatureDefinition.create(id, 이름, 아이콘폴더)`. ID는 전역에서 유일해야(회사명 포함 권장). 아이콘 16x16.png, 32x32.png. 같은 ID로 다시 만들면 기존 정의를 돌려준다(조회 기능은 없음). `editCommandId` 지정. `customFeatureCompute` 이벤트 연결.
3. 생성(실행 이벤트): 임시 B-Rep 바디 생성 → `comp.features.baseFeatures.add()` → `startEdit()` → `comp.bRepBodies.add(tempBody, baseFeat)` → `finishEdit()` → Combine(Cut) 피처.
   - 그다음 `customFeatures.createInput(def)` → `addCustomParameter(id, 이름, ValueInput, 단위, 표시여부)`(현재 항상 표시) → `addDependency(id, 개체)` → `setStartAndEndFeatures(baseFeat, combine)` → `customFeatures.add(input)`.
- 베이스 피처: 타임라인에 있지만 내용은 파라메트릭이 아니다. 그 안의 바디는 정적.

**계산(compute) 이벤트**
- Fusion이 큰 계산 도중 멈추고 호출한다. 이때 모델은 피처 생성 당시 상태(타임라인이 피처 바로 앞)로 되어 있다. 뒤 피처가 먹은 모서리도 사용 가능.
- 이때 할 수 있는 일: 베이스 피처 안 바디 수정, 스케치 내용 수정, 이 피처 소유 파라미터 수정. 그 밖에는 실패 가능.
- `custFeature.dependencies.itemById(...).entity`, `custFeature.parameters.itemById(...).value`.
- 바디 교체: `baseFeature.startEdit()` → `baseFeature.updateBody(body, newTempBody)` → `finishEdit()`.
- **연관성 유지를 위해 지우고 다시 만들지 말고 기존 형상을 갱신하라.**
- 실패 시 `eventArgs.computeStatus.statusMessages.addError(...)`. 타임라인 아이콘이 빨강(오류)/노랑(경고). 메시지는 정해진 몇 개만.
- ID 규칙: 임시 바디로 베이스 피처 바디를 만들면 면·모서리·정점에 ID가 자동 부여된다. 같은 방식으로 다시 만들면 ID가 일관되게 붙어 하위 피처가 계속 찾는다. `BRepBodyDefinition`으로 만들면 `associativeID`로 직접 지정 가능.

**편집**
- commandCreated: `ui.activeSelections.item(0).entity`로 편집 중인 피처를 얻는다. 값 입력의 초기값은 파라미터 `expression`(단위·수식 포함) 사용.
- activate: 마커 위치 저장(`timeline.item(markerPosition - 1)`) → `timelineObject.rollTo(True)`로 피처 앞으로 되감기 → `command.beginStep()`으로 트랜잭션 단계 표시(미리보기 중단 때 되감기가 취소되지 않게) → 의존 개체를 선택 입력에 `addSelection` (commandCreated에서는 선택을 조작할 수 없음).
- execute: 파라미터 `expression` 갱신 → 바디 갱신 → `dependency.entity = 새 개체` → 저장한 타임라인 개체로 `rollTo(False)` 복귀.
- 명령의 execute 안 작업은 하나의 실행 취소 항목으로 묶인다. executePreview는 매번 중단(abort)된다.
- 여러 피처를 묶은 노드는 내부 피처 앞으로 마커를 옮길 수 없다. 우회: 피처를 잠시 빼고 편집 후 다시 넣기.

**애드인이 없을 때**
- 기본 아이콘으로 표시, 이름은 유지. 편집하면 "애드인이 로드되지 않았다"는 대화상자.
- 표준 피처는 재계산되지만 노드가 노란 경고. 사용자 계산형은 형상이 갱신되지 않는다.
- 정식 출시 일정 없음.

---

#### 5. 속성(Attributes) (Attributes_UM)

**개념**
- 개체에 이름 있는 값을 붙인다. 문서에 저장되고 나중에 다시 찾을 수 있다.
- 두 용도: 개체에 "이름"을 붙여 나중에 찾기, 개체에 정보 저장하기.

**생성**
- `entity.attributes.add(groupName, name, value)`.
  - groupName: 애드인별 그룹. 같은 개체에서 이름 충돌 방지 + 그룹으로 검색. **회사+애드인 이름 조합 권장**(예: "ADSK-FlyThrough").
  - name: 그룹 안에서 유일.
  - value: **항상 문자열.** 복잡한 데이터는 JSON/XML로.
- 같은 이름이 이미 있으면 `add`는 값을 갱신한다.
- Design 객체 자체에도 속성을 붙일 수 있다(특정 개체와 무관한 설정 저장용).

**읽기**
- 개체에서: `attributes.itemByName(group, name)`(없으면 null), `item(i)`, `itemsByGroup(group)`, `groupNames`.
- 설계 전체 검색: `design.findAttributes(group, name)` → Attribute 배열.
  - 빈 문자열 = 전체. 예: `findAttributes('grp', '')`, `findAttributes('', 'FaceArea')`.
  - 정규식: `"re:"` 접두어. **전체 이름과 일치해야 한다.** 예: `re:ADSK.*`, `re:.*abc.*`.
- 삭제: `attrib.deleteMe()`.

**붙은 개체 얻기**
- `attribute.parent`. **개체가 없어졌으면 null.**
- B-Rep 개체(면·모서리·정점)에 붙인 속성은 자동 삭제되지 않는다. 필렛으로 모서리가 사라지면 parent가 null이 되고, 필렛을 지우거나 억제하면 다시 돌아온다. **항상 parent를 확인하라.**

**활용 예**
- 개체 하나에만 이름을 두려면: 이미 있으면 그대로, 없으면 같은 이름 속성을 전부 지우고 새로 추가.
- 설정 저장은 속성 여러 개 또는 하나에 구분자/JSON으로 묶기. 여러 개는 개별 갱신이 쉽고, 하나는 복잡한 데이터에 효율적.

---

#### 6. Arrange 피처 API (ArrangeFeature_UM)

**상태: 미리보기.** 알려진 문제:
- 길이·각도를 **문서 단위로 해석한다**(API는 원래 cm·라디안이어야 함).
- 엔벨로프에서 ArrangeOccurrences를 얻으면 오커런스가 틀리게 나온다.
- `EnvelopeDefinition.isPartialArrangeAllowed`는 값이 False면 읽기에 실패한다.
- `ArrangeComponent.quantity = -1`(전역 수량 사용) 설정 실패.
- `ArrangeComponent.isFiller`가 기대대로 동작하지 않는다.

**명령 개요(UI)**
- 유형: 2D True Shape, 2D Rectangular, 3D.
- 배치 대상은 "컴포넌트"지만 계산에 쓰는 형상은 따로다.
  - 바디 선택 → 그 바디로 계산.
  - 면 선택 → 그 면의 바디로 계산 + 그 면이 "위" 방향.
  - 스케치 선택(브라우저) → 그 스케치의 프로파일로 계산.
  - 컴포넌트 선택(브라우저) → 첫 번째 바디 사용.
  - **계산에 안 쓴 형상도 컴포넌트 전체가 함께 옮겨진다.**
- 엔벨로프(배치 영역): Plane(크기 지정한 사각형 + 구성 평면) 또는 Sketch/Face(프로파일이나 평면으로 임의 모양).
- 권장: 먼저 UI로 결과를 만들어 가능한지 확인하고 API로 재현.

**객체 모델(생성)**
- `comp.features.arrangeFeatures.createInput(ArrangeSolverTypes.Arrange2DTrueShapeSolverType)` — 그 밖에 `Arrange2DRectangularSolverType`, `Arrange3DSolverType`.
- `input.definition` → 2D면 `ArrangeDefinition2DInput`, 3D면 `ArrangeDefinition3DInput` ("Objects" 탭에 해당).
  - `globalRotation = ArrangeRotationTypes.AllRotationsArrangeRotationType`
  - `isGlobalDirectionFaceUp`, `isPartInPartAllowed`(2D True Shape만), `globalQuantity`, `grainDirection`, `isCreateCopies`.
- `input.arrangeComponents.add(x)` — x는 Occurrence, BRepBody, BRepFace("위" 면 지정), Profile.
  - 컴포넌트 단위 설정: `quantity`, `priority`(`ArrangePriorities.VeryHighArrangePriority` 등), `isFiller`, `rotationType`, `rotation`(True Shape), `isDirectionFlipped`, `zeroDirection`, `upDirection`.
- 엔벨로프: `input.setPlaneEnvelope(constructionPlane, 길이 ValueInput, 폭 ValueInput)` → `originXOffset`, `originYOffset`, `quantity`(엔벨로프 수 = 원판 수), `objectSpacing`, `envelopeSpacing`.
  - 그 밖에 `frameWidth`, `placementClearance`, `isPartialArrangeAllowed`.
  - Profile/Face 엔벨로프: `profilesAndFaces`. 3D 엔벨로프: 높이, 천장 여유.
- `arrangeFeatures.add(input)`.

**조회·편집**
- `ArrangeFeature`의 설정 상당수는 **Parameter 객체**를 돌려준다. `.value`로 읽고 쓰면 피처가 재계산된다.
- 재계산이 비싸므로 여러 값을 바꿀 땐: `design.timeline.markerPosition` 저장 → `arrange.timelineObject.rollTo(True)` → 값 변경 → `markerPosition` 복구. 계산 한 번만 일어난다.
- 조회 항목: `definition.solverType`, `arrangeComponents`(각 `occurrence`, `occurrenceOrFace`), `envelopeDefinition`(타입별: `ArrangePlaneEnvelopeDefinition`, `ArrangeProfileOrFaceEnvelopeDefinition`, `Arrange3DEnvelopeDefinition`).
- 결과: `arrange.resultEnvelopes` → 각 엔벨로프의 `occurrences`(ArrangeOccurrenceResult, `.occurrence.transform2.translation`) → `ArrangePlaneResultEnvelope.boundingBox`, `ArrangeProfileOrFaceResultEnvelope.profileOrFace`(면적은 `profile.areaProperties().area` 또는 `face.area`).

**예제 설계 구성**
- 각 파트를 `addNewComponent(trans)`로 별도 컴포넌트에. 큰 사각 틀(구멍 있는 프로파일 = `profileLoops.count == 2`), 작은 블록, 원 스케치만 있는 컴포넌트.
- 결과: 50x30 cm 엔벨로프 최대 4장, 간격 1 cm, 엔벨로프 간격 0.5 cm, 틀 3개, 블록 4개, 원은 남은 공간 채우기.

---

#### 7. 선택 필터 (SelectionFilters_UM)

- `ui.selectEntity(prompt, filter)`의 두 번째 인자, `SelectionCommandInput.addSelectionFilter(filter)`에 쓰는 문자열.
- 바디: `Bodies`(솔리드+곡면), `SolidBodies`, `SurfaceBodies`, `MeshBodies`.
- 면: `Faces`, `SolidFaces`, `SurfaceFaces`, `PlanarFaces`, `CylindricalFaces`, `ConicalFaces`, `SphericalFaces`, `ToroidalFaces`, `SplineFaces`.
- 모서리: `Edges`, `LinearEdges`, `CircularEdges`(원·호), `EllipticalEdges`, `TangentEdges`, `NonTangentEdges`.
- 정점: `Vertices`.
- 구조: `RootComponents`, `Occurrences`.
- 스케치: `Sketches`, `SketchConstraints`, `Profiles`, `Texts`, `SketchCurves`, `SketchLines`, `SketchCircles`, `SketchPoints`.
- 구성 형상: `ConstructionPoints`, `ConstructionLines`, `ConstructionPlanes`.
- 기타: `Features`, `Canvases`, `Decals`, `JointOrigins`, `Joints`.
- 참고: 컴포넌트 자체는 루트만 선택 대상(`RootComponents`). 나머지는 `Occurrences`로 고른다.

---

#### NestKit 관련

코드: `nestfusion/bridge.py`, `geom.py`, `results.py`, `camsetup.py`, `addin.py`, `fusion_addin/NestKit.py`를 직접 읽고 대조했다. 경로는 워크트리 기준.

### A. 이미 맞게 한 것

- **프록시 → 고유 좌표 통일** (bridge.py:263-265): 선택한 바디·면이 오커런스 문맥(프록시)이면 `nativeObject`로 바꾼 뒤 투영·복사한다. 투영 좌표계(면 frame)와 `tbm.copy(body)` 좌표가 같은 컴포넌트 공간이 되어 일관된다. 오커런스 변환은 무시되지만, 결과 위치를 새로 정하므로 문제 없다.
- **CAM 셋업에 루트 문맥 프록시 전달** (bridge.py:752-755): 결과 바디는 'Nest Result' 컴포넌트 안의 native 개체라서 `createForAssemblyContext(occ)`로 프록시를 만들어 `models`·`stockSolids`에 넣는다. 루트에 만든 경우(부품 설계)는 그대로 넘긴다. 문서의 "루트 형상만 프록시 없이 다룬다" 규칙과 일치.
- **API는 활성 컴포넌트를 쓰지 않는다**는 규칙대로, 스케치·돌출·베이스 피처를 모두 `comp`(결과 컴포넌트)에서 명시적으로 만든다 (bridge.py:428, 790, 828, 840, 883, 920).
- **결과 오커런스 변환 = 단위행렬** (bridge.py:397): 컴포넌트 공간 = 월드이므로 원판 오프셋·CAM 원점 계산(camsetup.py:25-33)이 그대로 맞는다.
- **B-Rep 평가기로 바깥 법선** (bridge.py:279): `face.evaluator.getNormalAtPoint` 사용. 문서가 권하는 방식(형상 평가기는 바깥 방향 보장 없음).
- **루프 읽기** (bridge.py:286-291, 326-343): `face.loops`의 `isOuter`로 외곽/구멍 구분. 코에지 순서대로, 점은 3D 모서리 평가기(`co.edge.evaluator.getStrokes`)로 얻고 `isOpposedToEdge`면 뒤집는다. 코에지 자체는 2D 매개변수 공간이라 3D 점에는 모서리 평가기가 맞다.
- **베이스 피처 사용법** (bridge.py:427-438, 481-486): 파라메트릭 설계일 때만 `baseFeatures.add()` → `startEdit()` → `bRepBodies.add(tmp, base)` → `finishEdit()`. 끝난 뒤 `base.bodies`에서 바디를 다시 찾는다. 직접 편집 설계에선 베이스 피처 없이 `bRepBodies.add(tmp)`. 예외 시 `finishEdit()` 후 정리(bridge.py:507-517).
- **설계 의도 확인** (bridge.py:357-364, 395-401): `design.designIntent == PartDesignIntentType`이면 컴포넌트를 만들지 않고 루트에 만든다. 속성이 없는 구버전은 `addNewComponent` 오류 메시지로 판단(results.py:44-47).
- **속성 사용** (bridge.py:406-414, 583, 614-617, 622-634): 값은 문자열, 셋업 이름 목록은 JSON으로 설계(Design)에 저장. 되돌리기는 `findAttributes(group, name)`로 찾고 **`attr.parent`가 None인 것은 건너뛴다** — 문서 권장 그대로.
- **선택 종류**: 바디·면·오커런스·루트 컴포넌트·프로파일·스케치를 받는다(bridge.py:151-170). Arrange가 받는 입력 종류(오커런스·바디·면·프로파일, 스케치→프로파일)와 거의 같고, "면을 고르면 그 면이 위"라는 규칙도 Arrange의 `isGlobalDirectionFaceUp`/면 선택과 같은 개념이다.

### B. 위험·불일치 (코드로 확인함)

1. **Assembly 설계에서 적용이 불분명한 오류로 실패** — bridge.py:357-364, 395-401.
   - `_is_part_design`은 Part만 확인한다. `AssemblyDesignIntentType`은 확인하지 않는다.
   - 문서: Assembly 설계에선 모든 컴포넌트가 외부여야 하고, 모델링(피처) 작업은 실패한다. 그래서 `addNewComponent`(내부 컴포넌트)나 `baseFeatures.add()`/돌출이 실패할 것이다. 이 오류는 `is_single_component_error`에 걸리지 않으므로 원문 오류가 그대로 사용자에게 간다.
   - 개선안: 적용 시작 전에 Assembly면 명확한 안내를 띄운다. 또는 문서 방식대로 `occurrences.addNewExternalComponent("Nest Result", app.data.activeFolder, Matrix3D.create())`로 외부 컴포넌트를 만들고 `occ.component`에 형상을 만든다(API에선 Edit in Place 불필요, 어셈블리 저장 때 함께 저장). 실제 동작은 Fusion에서 확인 필요.
2. **기준면 자동 선택이 포켓·카운터보어가 있는 파트를 뒤집는다** — bridge.py:268-273 + geom.py:80-101.
   - 면을 고르지 않으면 "가장 넓은 평면"을 기준면으로 삼고, 결과에서 그 면을 z=0(윗면)에 놓는다(바디는 z<0).
   - 한쪽 면에 막힌 포켓·카운터보어·모따기가 있으면 그 면은 개구부만큼 면적이 줄어든다. 그래서 반대쪽(평평한 면)이 기준이 되어 **결과에서 포켓 쪽이 아래로 간다.** 위에서 가공하는 CAM 셋업(윗면 Z0)과 맞지 않는다.
   - 관통 형상이면 위·아래 면적이 같아 `max`가 먼저 나온 면을 고른다 — 위아래가 임의로 정해진다.
3. **막힌 포켓 개구부가 "구멍"으로 읽힐 수 있다** — bridge.py:286-291.
   - 사용자가 포켓이 있는 쪽 면을 고르면, 그 면의 안쪽 루프(포켓 입구)가 `holes`로 들어간다. 문서상 안쪽 루프는 "경계"일 뿐 관통을 뜻하지 않는다.
   - 엔진은 구멍 안 배치(part-in-part)를 허용한다(nestengine/checker.py:7, 96-111). 그래서 실제로는 재료가 있는 포켓 바닥 자리에 다른 파트가 놓일 수 있다.
   - 개선안: 반대쪽 평행 면에도 같은 루프가 있는 것만 구멍으로 인정, 또는 바닥면이 있는지(루프 모서리에 붙은 면이 반대 기준면까지 이어지는지) 검사. 아니면 위·아래 두 면 중 안쪽 루프가 적은 면을 기준으로.
4. **오커런스 선택 시 하위 오커런스의 바디는 빠진다** — bridge.py:163-164.
   - `occ.bRepBodies`는 그 컴포넌트 자신의 바디만 준다. 하위 어셈블리를 골랐을 때 자식 컴포넌트의 바디는 읽지 않는다(경고도 없음). 필요하면 `occ.childOccurrences`를 재귀로 돌거나 `component.allOccurrences`를 쓴다.
5. **되돌리기가 "숨어 있는" 최신 결과 대신 이전 결과를 지울 수 있음** — bridge.py:614-620, results.py:33-41.
   - 문서: 개체가 지금 존재하지 않으면 `attribute.parent`가 null이고, 나중에 다시 나타날 수 있다(타임라인 되감기·억제 등).
   - 코드는 parent가 None인 속성을 버린 뒤 남은 것 중 최신 번호를 고른다. 사용자가 타임라인 마커를 최신 적용 결과 앞으로 되감아 둔 상태라면 그 결과가 목록에서 빠지고, **그 이전 적용 결과가 지워질 수 있다.** (Fusion에서 실제 재현은 안 함. 문서 규칙과 코드 논리로 추론.)
   - 개선안: 적용 번호 목록을 Design 속성(parent가 항상 있음)에도 기록하고, 최신 번호의 개체가 하나도 안 보이면 지우지 말고 안내.
   - 같은 이유로, 결과를 사용자가 손으로 지운 경우 `setups-<id>` 설계 속성과 해당 CAM 셋업은 정리되지 않고 남는다(bridge.py:622-634는 최신 그룹의 기록만 처리).
6. **속성 그룹 이름** — results.py:12 `ATTR_GROUP = "NestKit"`.
   - 문서는 회사명+애드인 이름(예: "ADSK-FlyThrough")을 권한다. 지금도 동작은 하지만 다른 애드인과 충돌 여지가 조금 있다. 바꾸면 기존 문서의 되돌리기 호환을 따로 처리해야 하므로 우선순위 낮음.

### C. 쓸 만한 API

- `Design.designIntent` + `Occurrences.addNewExternalComponent(name, folder, transform)` + `UserInterface.createCloudFolderDialog()` — Assembly 설계 지원(B-1).
- `BRepShell.isVoid`, `BRepFace.loops`/`BRepLoop.isOuter`, `SurfaceEvaluator.isParamOnFace` — 관통 구멍 판별(B-3)에 활용 가능.
- `BRepEdge.faces`(모서리가 잇는 두 면) — 안쪽 루프 모서리의 이웃 면을 따라가 관통 여부 확인.
- `ExtrudeFeature.startFaces/endFaces/sideFaces` — 파일 파트를 돌출로 만들 때(bridge.py:908-949) 윗면을 정확히 집을 수 있다(라벨·CAM 기준 등).
- `SelectionCommandInput` + 필터(`SolidBodies`, `PlanarFaces`, `Occurrences`, `Profiles`, `Sketches`) — 지금은 팔레트에서 `activeSelections`를 그대로 읽고 맞지 않는 종류는 조용히 무시한다(bridge.py:151-172). 명령 대화상자 방식이면 잘못된 선택을 아예 막을 수 있다.
- `occurrences.addExistingComponent(comp, transform)` — 바디 복사 대신 원본 컴포넌트를 배치 행렬로 인스턴스화하면 원본 수정이 결과에 반영된다(연관성). 단, 컴포넌트 안 모든 바디·하위 형상이 같이 움직이므로 "바디 하나 = 파트" 구조와는 맞지 않을 수 있다.
- 사용자 정의 피처(CustomFeature)로 결과 피처들을 타임라인 노드 하나로 묶는 것은 매력적이지만 **미리보기 기능이고 문서가 배포용 사용을 금한다.** 지금은 쓰지 않는 것이 맞다.

### D. Fusion Arrange vs NestKit

| 항목 | Fusion Arrange (2D True Shape) | NestKit |
|---|---|---|
| 상태 | API 미리보기, 알려진 버그 5개(단위를 문서 단위로 해석, quantity −1 실패, isFiller 오동작, isPartialArrangeAllowed False 읽기 실패, 엔벨로프의 오커런스 오류) | 자체 엔진(별도 프로세스), 자체 검사기 |
| 결과 형태 | 타임라인의 파라메트릭 피처. **컴포넌트(오커런스)를 옮기거나 복사**(`isCreateCopies`) | 'Nest Result' 컴포넌트에 **정적 바디 복사본**(베이스 피처, `tbm.copy`+`transform`) — 원본 수정이 반영되지 않음 |
| 입력 | 오커런스·바디·면·프로파일. 컴포넌트 전체가 함께 이동 | 바디·면·오커런스·프로파일·스케치 + DXF/SVG 파일 파트(돌출로 생성) |
| 원판 | 사각 평면 엔벨로프(수량·간격) 또는 프로파일/면으로 된 임의 모양 엔벨로프, 3D | 사각 원판(폭·높이·수량·여백), 원판별 두께·그룹, 원판을 +X로 50 mm 간격 배치(bridge.py:44, 381-385) |
| 회전 | `ArrangeRotationTypes`(전역/개별), `rotation` | 파트별 각도 목록(기본 0/90/180/270, bridge.py:46) |
| 우선순위 | `ArrangePriorities`(VeryHigh 등) | priority 1/2/3 (nestengine/io_json.py:122-124) |
| 구멍 안 배치 | `isPartInPartAllowed` | 지원(checker.py) |
| 결 방향 | `grainDirection` | 없음 |
| 채우기 파트 | `isFiller`(현재 오동작) | 없음 |
| 간격 | `objectSpacing`, `frameWidth`, `placementClearance`, `envelopeSpacing` | `tool_diameter`, `extra_gap`, 원판 `margin` |
| 부가 기능 | 없음 | 잔재 절단선, 공통선 절단 경로, 파트 번호 각인, 포켓, 원판별 CAM 셋업 자동 생성·WCS 맞춤, 속성 기반 되돌리기, Part 설계 지원 |
| 재계산 | 설정 변경 시 자동 재계산(비쌈 → 마커를 앞으로 옮겨 일괄 변경 권장) | 다시 실행해 새로 적용 |

시사점
- NestKit의 차별점은 CAM 연계(셋업·원점·절단 경로·각인·잔재)와 파일 파트, Part 설계 지원이다. 배치 자체는 Arrange와 겹친다.
- Arrange에만 있는 것: **임의 모양 엔벨로프(잔재 판·불규칙 원판)**, 결 방향, 채우기 파트, 연관성 유지. 사용자 요구가 있으면 NestKit 엔진에 "프로파일/면을 원판으로" 입력을 추가하는 것을 검토할 만하다.
- Arrange를 내부 솔버로 쓰거나 비교 기준으로 돌린다면: 미리보기·버그 목록 때문에 길이는 `ValueInput.createByString('50 cm')`처럼 **단위를 명시한 문자열**로 넘겨 문서 단위 버그를 피하고, `isPartialArrangeAllowed`는 읽지 말고, 결과 위치는 `resultEnvelopes[i].occurrences[j].occurrence.transform2`로 읽는다(단 "엔벨로프에서 얻는 오커런스가 틀린다"는 버그가 있으니 검증 필요). Arrange는 오커런스를 옮기므로 컴포넌트 하나에 바디가 여럿인 설계에서는 NestKit의 바디 단위 처리와 결과가 다르다.


---

### Fusion API 사용자 매뉴얼 요약 — UI·명령·팔레트·이벤트·스레드 (C 묶음)

대상 페이지: UserInterface_UM, Commands_UM, CommandInputs_UM, Palettes_UM, Events_UM, Threading_UM, OpeningFilesFromWebPage_UM

---

#### 1. User-Interface Customization (UserInterface_UM)

### 위치 고르기 원칙
- UI 공간은 좁다. 비슷한 기능이 있는 곳에 버튼을 둔다. 예: 모델 수정 → DESIGN의 MODIFY 패널, 보기 관련 → 아래쪽 Navigation 툴바.
- 새 탭·새 패널은 기능이 기존 것과 확실히 다를 때만 만든다. 아무 데나 두면 사용자가 싫어한다.

### UI 구조
- **Toolbar**: 컨트롤을 담는 그릇. 항상 보이는 툴바 3개. ID: `QAT`(왼쪽 위, 파일 명령), `QATRight`(오른쪽 위, 계정·도움말), `NavToolbar`(아래 가운데, 보기 명령).
  - `ui.toolbars.itemById('QAT')` 로 가져온다.
- **Workspace**: UI 구조의 최상위. 작업공간을 바꾸면 툴바 탭·브라우저·그래픽까지 바뀐다.
- **Toolbar Tab**: 작업공간마다 따로 있다. 예: Design의 SOLID, SURFACE, MESH, SHEET METAL, TOOLS.
- **Toolbar Panel**: 탭 안의 묶음. 패널 본체 + 드롭다운 두 부분. 사용자가 More 버튼의 "Pin to Toolbar"로 어떤 명령을 패널에 보일지 정한다.
  - 패널 ID는 **작업공간 안에서 유일**. 작업공간+패널 ID만 알면 된다(탭을 거쳐도 같은 패널).
  - 작업공간의 패널을 돌면 많은 패널의 `isVisible`이 False다. 탭을 바꿀 때 Fusion이 켜고 끈다.

### 컨트롤과 명령 정의
- 컨트롤 4종: command, drop-down, split-button, separator.
- 컨트롤은 자리표시일 뿐. 글자·아이콘·툴팁 등은 모두 **CommandDefinition**에서 온다.
- 하나의 명령 정의를 여러 곳(여러 작업공간)에 둘 수 있다. 패널에 핀된 명령은 패널과 드롭다운에 컨트롤이 **2개** 생기지만 정의는 하나.
- 정의의 속성을 바꾸면(예: `isEnabled=False`) 이를 참조하는 모든 컨트롤에 반영된다.
- 어느 컨트롤을 눌러도 정의의 `commandCreated` 이벤트가 발생한다.
- 명령 정의 3종: button, check box, list. 각각 `ButtonControlDefinition`, `CheckBoxControlDefinition`, `ListControlDefinition`(공통 부모 `ControlDefinition`)이 붙는다.
  - list: 체크박스 목록·라디오 목록(상태 기억), 텍스트 목록(선택 상태 없음).
- 예시 순서: `cmdDefs.addButtonDefinition(id, 이름, 툴팁, 리소스폴더)` → `commandCreated.add(handler)` 하고 **handler를 전역 리스트에 보관** → `ui.workspaces.itemById('FusionSolidEnvironment').toolbarPanels.itemById('SolidScriptsAddinsPanel')` → `controls.addCommand(def)` → `isPromotedByDefault = True`, `isPromoted = True` (패널에 보이게).

### 정리(cleanup)
- Fusion은 UI 변경을 기억하지 않는다. 다음 실행 때 기본 상태로 돌아가므로 애드인은 시작할 때마다 다시 만든다.
- 사용자가 Scripts and Add-Ins로 애드인을 멈추면 버튼은 남지만 "죽은" 버튼이 된다(처리할 애드인이 없음).
- 그래서 `stop` 함수에서 **명령 정의와 컨트롤을 모두** `deleteMe()` 해야 한다.
  - 예: `ui.commandDefinitions.itemById(id).deleteMe()`, `panel.controls.itemById(id).deleteMe()` (둘 다 None 확인).

### 아이콘
- 아이콘은 **폴더**로 지정. 폴더 안 파일 이름이 정해진 규칙을 따른다. PNG 또는 SVG(권장, 글자가 없는 아이콘에 특히).
- 크기: 작은 아이콘 16x16(툴바·드롭다운), 큰 아이콘 32x32(패널). 단순 확대본이 아니라 선 굵기는 같게, 작은 쪽은 디테일을 줄인다.
- 고해상도: 작은 아이콘 16x16 + 32x32(`16x16@2x`), 큰 아이콘 32x32 + 64x64(`32x32@2x`). 총 4장. 작은 아이콘의 @2x와 큰 아이콘 32x32는 서로 바꿔 쓰면 안 된다.
- 토큰: `@2x`/`@2X`(SVG에는 불필요), 테마 `-light_gray`, `-dark_blue`, `-normal`(토큰 없음 = normal, 대체용).
- 파일이 없으면 다른 크기를 늘려 쓰거나 **물음표 그림** 자리표시를 만든다. 물음표가 보이면 파일이 빠진 것.
- SVG 1.2 + SVG 2.0 일부 지원. 모르는 요소는 무시되어 그림이 달라질 수 있다.
- 리소스 경로는 절대 또는 상대. 상대 경로는 메인 .py/.dll/.dylib 기준. 명령마다 폴더 하나.

### 컨트롤 위치 정하기
- UI ID 목록은 공개되지 않는다(애드인이 바꿀 수 있어 동적). "Write user interface to a file" 샘플 스크립트로 현재 UI를 XML로 뽑아 ID를 찾는다(VS Code에서 Ctrl+K Ctrl+0 등으로 접기).
- `controls.addCommand(def, 기준컨트롤ID, isBefore)` — 예: `createPanel.controls.addCommand(def, 'EmbossCmd', False)` 는 Emboss 뒤에 추가.
- 알려진 ID: 작업공간 `FusionSolidEnvironment`, 탭 `SolidTab`, 패널 `SolidCreatePanel`, `SolidScriptsAddinsPanel`, QAT 파일 메뉴 `FileSubMenuCommand`, 3D 프린트 `ThreeDprintCmdDef`.
- 탭을 거쳐도 된다: `designWS.toolbarTabs.itemById('SolidTab').toolbarPanels.itemById(...)`.

---

#### 2. Fusion Commands (Commands_UM)

### 개요
- 명령: 버튼 클릭 → 대화상자로 입력 → 미리보기 → 결과(되돌리기 가능).
- 애드인은 Fusion 시작 시 자동 로드되어 `run`에서 명령 정의와 버튼을 만든다. 그 뒤 배경에서 대기.
- 버튼 클릭이든 `CommandDefinition.execute()` 호출이든, Fusion이 새 `Command` 객체를 만들고 `commandCreated`를 발생시킨다. 여기서 다른 명령 이벤트를 연결하고 대화상자 내용을 정의한다.

### 기본 애드인 패턴
- `handlers = []` 전역 리스트에 **모든 핸들러를 보관**한다(Python만 필요 — 안 하면 가비지 컬렉션으로 사라짐).
- `run`: 정의 생성 → commandCreated 연결 → 패널에 버튼 추가(`ui.allToolbarPanels.itemById('SolidScriptsAddinsPanel')`).
- commandCreated 핸들러: `args.command`의 `execute`에 핸들러 연결(이것도 handlers에 보관).
- execute 핸들러: 실제 작업.
- `stop`: 정의와 컨트롤 삭제.

### 트랜잭션
- execute 핸들러 안의 모든 생성·편집은 **한 트랜잭션**으로 묶인다. 되돌리기 한 번에 모두 취소되고, 되돌리기 목록에 명령 이름이 뜬다.
- 명령 밖에서 API로 바꾸면 API 호출마다 되돌리기 항목이 따로 생긴다(삼각형 3선 → 되돌리기 3번).

### 스크립트에서 명령 쓰기
- 정의를 만든 뒤 `def.execute()`로 직접 실행. Python 스크립트는 `run` 끝나면 자동 종료되므로 `adsk.autoTerminate(False)`로 유지, execute 핸들러 끝에서 `adsk.terminate()`.

### 대화상자
- commandCreated에서 command input을 하나라도 만들면 대화상자가 뜬다(OK/CANCEL). 입력이 없으면 대화상자 없이 바로 execute.
- 위치·너비는 모든 명령이 공유, 높이는 입력 수에 따라 자동. `setDialogInitialSize`(사용자가 바꾸면 그 값을 기억), `setDialogMinimumSize`.
- `isOKButtonVisible`, `okButtonText`, `cancelButtonText`.

### 이벤트
- **execute**: OK 클릭 시. 입력이 모두 유효해야 OK가 켜진다. commandCreated에서 조건이 안 맞으면 메시지 띄우고 return 가능.
- **inputChanged**: 입력을 바꿀 때마다. 다른 입력의 `isVisible`/`isEnabled`/값/목록을 바꾼다. `eventArgs.input`이 바뀐 입력, `eventArgs.firingEvent.sender.commandInputs`로 전체 입력. **여기서 모델을 바꾸면 안 된다**(선택이 지워짐). 생성·편집은 execute/executePreview에서만.
- **validateInputs**: 자체 검증. `eventArgs.areInputsValid = False`면 OK 비활성.
- **executePreview**: 입력이 바뀔 때마다 미리보기. 한 트랜잭션으로 묶이고 다음 미리보기 전에 자동 취소(abort). execute 직전에도 취소된다. 미리보기 결과를 그대로 쓰려면 `eventArgs.isValidResult = True` → execute가 발생하지 않음. 미리보기가 느리면 간단한 형상만 보여 주는 것도 방법.
- **activate**: 대화상자가 뜬 뒤, 사용자 조작 전. 선택 입력 미리 채우기(`addSelection`)는 여기서. Pan/Orbit 같은 비종료 명령 뒤에 다시 발생할 수 있다(여러 번).
- **deactivate**: 비종료 명령 때문에 잠시 비활성될 때.
- **destroy**: 마지막. OK/Cancel/다른 명령으로 끝남 등 어떤 경우에도 발생. 최종 정리용.
- **selectionEvent**: 선택 입력이 있을 때만. 마우스가 선택 가능한 대상 위로 올 때(하이라이트 전) 발생. `eventArgs.selection.entity` 검사 후 `isSelectable=False`로 거르기. `additionalEntities`로 함께 선택할 대상 추가(예: 접하는 모서리). `firingEvent.activeInput`으로 어느 입력인지.
- 마우스: mouseClick, mouseDoubleClick, mouseDown, mouseDrag, mouseDragBegin, mouseDragEnd, mouseMove, mouseUp, mouseWheel. 키보드: keyDown, keyUp. **명령 실행 중에만** 발생.

### 기타 사실
- `sketch.isComputeDeferred = True`로 스케치 계산을 미뤄 빠르게 그린다(끝나면 False).

---

#### 3. Command Inputs (CommandInputs_UM)

- 대화상자는 command input 목록. API는 Fusion 입력 중 일부만 지원(점차 추가).
- **AngleValue / DistanceValue**: 대화상자 값 + 그래픽 창 드래그 위젯. 위치를 정할 정보가 모일 때까지 처음엔 invisible/disabled로 두고 나중에 켠다(끄면 위젯도 숨김).
- **BoolValue**: 4가지 모양. `addBoolValueInput`의 `isCheckBox`/`resourceFolder` 조합 — 체크박스(True, 빈 문자열), 상태 있는 아이콘 버튼(True, 폴더), 클릭 아이콘 버튼(False, 폴더), 클릭 텍스트 버튼(False, 빈 문자열). `isFullWidth=True`면 왼쪽 이름 없이 가운데 버튼.
- **BrowserCommandInput**: 대화상자 안에 HTML을 표시. 애드인과 HTML이 서로 데이터를 주고받을 수 있음(팔레트 페이지 참고).
- **ButtonRow**: 버튼 줄. `isMultiSelectEnabled`로 다중/단일 선택.
- **Direction**: 버튼 + 그래픽 화살표로 +/− 방향.
- **DropDown**: `CheckBoxDropDownStyle`(체크 목록, 아이콘 없음), `LabeledIconDropDownStyle`(아이콘+하나 선택; 아이콘 없으면 라디오 표시), `TextListDropDownStyle`(텍스트만, 내용이 바뀌는 목록에 적합).
- **FloatSlider / FloatSliderList, IntegerSlider / IntegerSliderList**: 범위 안 값 1~2개. List형은 미리 정한 값만.
- **FloatSpinner / IntegerSpinner**: 값 입력 + 위아래 화살표 증감.
- **Group**: 접고 펼 수 있는 묶음. 자주 안 바꾸는 입력을 접어 두기 좋음.
- **Image**: PNG, 투명 배경 지원, 원래 크기로 표시. `isFullWidth`로 가운데 정렬.
- **RadioButtonGroup**: 라디오 버튼 묶음.
- **Selection**: 형상 선택. 필터·개수 제한.
- **StringValue**: 아무 문자열, 검증 없음. 읽기 전용으로 표 안 텍스트 표시에 씀.
- **Tab**: 대화상자를 탭으로 나눔. 탭 안에 그룹 포함 모든 입력 가능.
- **Table**: 다른 입력을 행·열로 배치하는 틀(일반 데이터 표 아님). Selection과 ButtonRow는 표에 못 넣음. 입력 하나는 한 칸에만. 먼저 `inputs.add...`로 만들고 `table.addCommandInput(input, row, col, rowSpan, colSpan)`; 툴바는 `addToolbarCommandInput`. 속성: `minimumVisibleRows`, `maximumVisibleRows`, `columnSpacing`, `rowSpacing`, `tablePresentationStyle`, `hasGrid`. 열 너비 비율 예: `'1:1'`. inputChanged에서 행 추가 가능.
- **TextBox**: 여러 줄 입력 또는 HTML 서식 텍스트(굵게, 링크, `<div align="center">`). `isFullWidth`는 모든 입력에 있음.
- **Triad**: 그래픽 3축 조작기(이동·회전·크기·뒤집기). 컨트롤이 많이 생기므로 그룹에 넣는 것이 관례. 축별로 켜고 끔. `transform`(get/set), `positionTransform`(읽기 전용, 크기 제외), `lastTransform`(직전 값), `lastChangeMade`(무슨 변화인지 enum). 조작 시 inputChanged 발생.
- **ValueCommandInput**: 단위가 있는 값. 잘못된 값이면 빨간 글자 + OK 비활성. 이전 값 목록·Measure 드롭다운.

---

#### 4. Palettes and Browser Command Inputs (Palettes_UM)

### 팔레트 성격
- 명령과 무관, 명령의 수명 규칙 없음. 사용자가 다른 명령을 실행해도 계속 표시.
- 특정 문서와 무관. **현재 작업공간에 있는 동안** 유지.
- 내용은 HTML. "Fusion 안에 떠 있는 브라우저".
- **팔레트의 JavaScript는 Fusion API를 호출할 수 없다.** 이벤트로 애드인에 데이터를 넘기고, 애드인이 API를 호출한다.
- 창 가장자리·다른 팔레트에 도킹 가능, 애드인이 완전히 제어.

### 만들기
- `ui.palettes.add(id, 이름, html경로, isVisible, showCloseButton, isResizable, width, height, useNewWebBrowser)`.
  - id는 세션 안 모든 팔레트 중 유일.
  - html: 절대 경로, 애드인 .py 기준 상대 경로, 또는 **웹 URL**(예: `http://www.autodesk.com`).
  - 먼저 안 보이게 만들고 `setPosition` 등 속성을 정한 뒤 `isVisible = True` 하는 방식을 예시로 보여 줌.
  - **마지막 인자 `useNewWebBrowser`**: 기본값 False = 옛 CEF 브라우저. True = 새 Qt 웹 브라우저. CEF 지원은 없어질 예정이고 그때는 무조건 Qt가 된다. **True로 설정을 강력 권장.** 알려진 차이는 `adsk.fusionSendData`의 동작뿐.
- `ui.palettes`로 기본 팔레트까지 모두 조회 가능.

### BrowserCommandInput
- 명령의 commandCreated에서 다른 입력처럼 만든다. 만든 순서대로 표시, 왼쪽 이름 + 오른쪽 브라우저. 통신은 팔레트와 거의 같다.

### 애드인 ↔ HTML 통신
- **애드인 → HTML**: `palette.sendInfoToHTML(action, data)` (문자열 2개; 보통 data는 JSON). Fusion은 내용을 검사하지 않는다.
  - JS 쪽: `window.fusionJavaScriptHandler = {handle: function(action, data){ ... return 'OK'; }}`. 반환 문자열이 `sendInfoToHTML`의 반환값. **빈 문자열 반환은 오류로 간주** — 성공·실패 모두 뭔가 반환.
- **HTML → 애드인**: JS에서 `adsk.fusionSendData(action, data)`. 애드인은 `Palette.incomingFromHTML` 이벤트(`HTMLEventHandler`)로 받고, `HTMLEventArgs.action`/`.data`로 읽고, `returnData`로 값을 돌려준다.
  - CEF: 동기 — JS가 멈추고 반환값이 바로 옴.
  - Qt: **비동기 — Promise 반환**. `.then(result => ...)`로 받아야 한다.
- BrowserCommandInput은 `Command.incomingFromHTML` 이벤트 하나로 모든 브라우저 입력을 받고, `HTMLEventArgs.browserCommandInput`으로 출처를 구분.
- 관련 샘플: Palette sample, BrowserCommandInput sample.

### 디버깅
- 기본은 브라우저 개발자 도구 사용 불가. 환경설정(Preferences)에서 켜면 디버깅 가능. JS에서 `debugger;` 사용 예.

### 팔레트 수명
- 팔레트를 보이고·숨기고·지우는 것은 애드인 책임.
- **작업공간을 바꾸면(Design→Manufacture 등) Fusion이 모든 팔레트를 삭제한다.** 잡고 있던 Palette 객체는 `isValid == False`가 되고 아무 기능도 안 된다. 필요하면 다시 만든다. `UserInterface.workspacePreActivate` 이벤트에서 직접 지워도 된다.

---

#### 5. Events in the Fusion API (Events_UM)

- 이벤트로 버튼 클릭, 미리보기, 입력 검증, 선택, 실행 등을 알 수 있다. 핸들러를 만들어 이벤트에 연결.
- 각 이벤트 도움말의 "Syntax"에 핸들러 예시 코드가 있다. Python 탭은 2개: "Python Using fusion360utils"(애드인 템플릿 라이브러리 사용)와 순수 "Python".
- 이벤트는 해당 객체의 같은 이름 속성으로 접근(예: `UserInterface.commandStarting`). 도움말의 "Events" 섹션에 목록.
- 이벤트 객체는 `Event`를 상속: `add`(연결), `remove`(해제), `name`, `sender`(발생시킨 객체; 예: commandStarting의 sender는 UserInterface).
- **핸들러 타입은 이벤트 타입과 맞아야 한다**(예: `ApplicationCommandEvent` ↔ `ApplicationCommandEventHandler`). 모든 핸들러는 `notify` 메서드 하나.
- `notify(args)`의 args는 `EventArgs` 상속. 공통 `firingEvent`. 이벤트별 추가 속성(예: `ApplicationCommandEventArgs.commandDefinition`, `commandId`, `isCanceled` — 시작하는 명령 취소 가능).

---

#### 6. Working in a Separate Thread (Threading_UM)

### 핵심 원칙
- Fusion 대부분과 UI, 그리고 **애드인 코드는 하나의 메인 스레드**에서 돈다. 애드인 함수가 실행되는 동안 Fusion은 다른 일을 못 한다.
- 이벤트 방식으로 Fusion과 애드인들이 메인 스레드를 나눠 쓴다(run → 반환, 이벤트 핸들러 → 반환).
- 메인 스레드를 오래 잡는 루프(예: 파일 감시)는 Fusion을 막는다. `adsk.doEvents()`로 잠깐 양보할 수 있지만 **장기 루프에 쓰면 결국 크래시 가능** — 부적절.
- 해법: 작업 스레드를 만들고, **사용자 정의 이벤트(custom event)** 로 메인 스레드에 알린다.

### 사용자 정의 이벤트
- Fusion API는 스레드를 만들지도 관리하지도 않는다. 언어(Python/C++)의 스레드를 쓴다.
- API가 주는 것: 작업 스레드가 이벤트를 발생시켜 메인 스레드의 애드인 핸들러가 실행되게 하는 기능.
- **작업 스레드에서 Fusion 안의 일을 절대 하지 말 것.** `messageBox`조차 크래시를 일으킬 수 있다. 디버깅은 Windows에서 `ctypes.windll.user32.MessageBoxW(None, "msg", "title", 1)` 같은 것을 쓴다.
- 이벤트는 **이름으로 식별** → 다른 애드인이 내 custom event를 발생시켜 애드인끼리 통신할 수도 있다.
- 사용 예: 웹에서 데이터 받아 대화상자 채우기, CSV 파일 변경 감시 후 파라미터 갱신.

### 절차
1. custom event 등록(`app.registerCustomEvent(id)`) 후 핸들러 연결(`.add(handler)`).
2. 작업 스레드 생성·시작.
3. 작업 스레드가 정보를 넘길 때 `app.fireCustomEvent(id, additionalInfo문자열)` → Fusion이 메인 스레드에서 핸들러 호출.
   - **핸들러에서 모델을 만들거나 바꿀 때(되돌리기 항목이 생기는 작업)는 먼저 실행 중인 명령을 끝낸다:**
     `if ui.activeCommand != 'SelectCommand': ui.commandDefinitions.itemById('SelectCommand').execute()`
4. 정리: custom event 등록 해제(`unregisterCustomEvent`).
- 샘플 2개: 타이머 스레드가 1~15 난수를 보내 파라미터 "d1"을 갱신 / 명령 대화상자의 표를 스레드 데이터로 주기적으로 채움.

---

#### 7. Opening Files from a Web Page (OpeningFilesFromWebPage_UM)

- Fusion 설치 시 `fusion360://` 프로토콜 핸들러가 등록된다. 웹 링크로 Fusion에서 파일을 열거나(새 디자인) 현재 디자인에 컴포넌트로 삽입. 로컬·원격 파일 모두. Fusion이 꺼져 있으면 실행된다.
- 형식: `fusion360://host/?command=open&file=<인코딩된 경로>`. `host/?` 부분은 선택이지만 **권장**(일부 브라우저에서 없으면 실패).
- 처음 클릭 시 브라우저 보안 확인창이 뜬다.
- **command**(필수): `open` 또는 `insert`.
  - `open`: "New Design from File"과 같음. 원본과 독립된 새 디자인, 저장 시 위치·이름 지정 필요. `file` 필수.
  - `insert`: 활성 디자인에 새 컴포넌트로 삽입. Fusion이 꺼져 있으면 시작 후 빈 디자인에 삽입.
- 지원 형식: f3d(히스토리 포함), STEP/IGES/SAT/SMT(바디), STL/OBJ(메시 바디; open이면 직접 모델링 디자인). 확장자로 형식을 판단.
- **인코딩 필수**: JS `encodeURIComponent`, Python `urllib.parse.quote_plus`. 예: `/` → `%2F`.
- 선택 인자:
  - `NoMove=true`(insert만): 삽입 후 Move 명령 안 띄움(grounded 컴포넌트가 있으면 원래 안 뜸).
  - `NoFit=true`(insert만): 뷰 맞춤 안 함.
  - `Extension=.stp` 등(open/insert): 확장자 없는 파일의 형식 지정. 대소문자 무시.
  - `properties`: 인코딩된 JSON. `PartName`, `PartNumber`(기본=PartName), `Description` 3개만 지원.
  - `privateInfo`: Fusion은 읽지 않고 이벤트로 애드인에 전달(형식 자유, 인코딩만 필요). 재질·제조사·가격 등을 속성으로 붙일 때.
  - `id`(insert만): 전 세계적으로 유일한 부품 ID(GUID 등). 같은 id 컴포넌트가 이미 있으면 삽입을 취소하고 기존 컴포넌트를 복사(인스턴스 추가) → BOM 중복 방지.
- 이벤트(Application 객체): `insertingFromURL`, `openingFromURL`(시작 전, `WebRequestEventArgs.isCanceled=True`로 취소 가능), `insertedFromURL`(properties·id·privateInfo + 만든 Occurrence 제공), `openedFromURL`(만든 문서 제공).
- URL 길이 제한: 브라우저마다 다르나 **2000자 미만**이 안전. 넘으면 privateInfo에 최소 정보만 넣고 애드인이 웹 서비스를 호출.

---

#### NestKit 관련

NestKit 구조(코드에서 확인): 팔레트는 `ui.palettes.add(..., url, ...)`로 애드인 안 로컬 HTTP 서버(`http://127.0.0.1:8765~`)의 `demo/index.html`을 연다. HTML은 `fetch()`로 서버와 통신하고(`sendInfoToHTML`/`fusionSendData`/`incomingFromHTML`은 쓰지 않음), 서버 요청 스레드가 `MainThreadRunner.call()`로 custom event를 발생시켜 메인 스레드에서 Fusion API를 실행한 뒤 결과를 기다린다. 네스팅 엔진은 별도 프로세스(`SubprocessEngine`).

### 이미 매뉴얼대로 잘 된 것
- **Fusion API는 메인 스레드에서만**: 서버가 부르는 브리지 공개 메서드 `info`/`selection_parts`/`apply`/`undo_apply`가 모두 `runner.call(...)`을 거친다 (nestfusion/bridge.py:123-130, 596-597; demo/server.py:590, 672, 674, 713). `nestengine`·`nestimport`·`nestexport`·`demo`에는 `import adsk`가 없다. 작업 스레드에서 `messageBox`를 부르지 않는다(로그만 사용).
- **custom event 절차**: 이전 실행의 잔여 등록을 먼저 해제 → 등록 → 핸들러 연결 (bridge.py:59-65), `fireCustomEvent(EVENT_ID, job_id)`로 job id 문자열만 넘김 (bridge.py:72), 정리 시 `remove` + `unregisterCustomEvent` (bridge.py:94-99). 핸들러 타입 일치(`CustomEventHandler`, bridge.py:102).
- **핸들러 참조 유지**: `_CallHandler`는 `runner.handler`로, runner는 `_state`에 보관 (bridge.py:64, addin.py:109). `_CommandCreated`는 `_state["handlers"]`에 (addin.py:109-110), 실행 핸들러는 `self.exec_handlers`에 보관 (addin.py:164-166).
- **stop 정리**: 팔레트 삭제, 유틸리티 탭 컨트롤 삭제, 솔리드 탭 자체 패널 삭제, 명령 정의 삭제 (addin.py:123-142) — 매뉴얼이 요구한 "정의와 컨트롤 모두 삭제"를 충족. 그 뒤 서버 종료 → 엔진 프로세스 종료 → custom event 해제 순서도 적절(서버가 먼저 멈춘 뒤 이벤트 해제).
- **입력 없는 명령**: commandCreated에서 입력을 만들지 않고 execute만 연결 → 대화상자 없이 바로 실행(매뉴얼 설명과 일치, addin.py:161-166).
- **팔레트 재생성**: `show_palette`가 Palette 객체를 캐시하지 않고 매번 `ui.palettes.itemById(PALETTE_ID)`로 찾고 없으면 새로 만든다 (addin.py:115-120). 작업공간 전환으로 팔레트가 지워져도 버튼을 다시 누르면 복구된다.
- **팔레트에 웹 URL 사용**: 매뉴얼이 명시적으로 허용(`http://...`).
- **아이콘 폴더**: `fusion_addin/resources/NestKit/`에 `16x16.png`, `16x16@2x.png`, `32x32.png`, `32x32@2x.png` 4장 — 매뉴얼의 4장 규칙과 일치. 폴더가 없으면 아이콘 없이 정의 (addin.py:85-91).
- **패널 ID**: `SolidScriptsAddinsPanel`(매뉴얼 예제와 같은 ID), `FusionSolidEnvironment`/`SolidTab` 사용 (addin.py:20-23).
- **오래된 BRep 참조 검사**: 캐시한 바디를 쓰기 전에 `isValid` 확인, 아니면 entity token으로 다시 찾음 (bridge.py:345-355).
- **늦게 도착한 이벤트 무시**: 시간 초과 시 job을 지우므로 나중에 이벤트가 와도 `run_job`이 아무것도 안 함 (bridge.py:73-76, 82-85).

### 매뉴얼과 어긋나거나 위험한 것
1. **CAM 셋업 만들 때 작업공간 전환 → 팔레트가 지워질 수 있음 (중요).** `_cam()`이 CAM 제품이 없으면 `ui.workspaces.itemById("CAMEnvironment").activate()` 후 원래 작업공간으로 `prev.activate()` 한다 (nestfusion/bridge.py:642-657, 특히 651, 654). 매뉴얼: "작업공간을 바꾸면 Fusion이 모든 팔레트를 삭제한다". 즉 팔레트에서 '적용(CAM 셋업 포함)'을 누른 그 팔레트가 요청 처리 중에 사라질 수 있고, 응답을 받을 페이지가 없어진다. 다시 띄우는 코드(`workspaceActivated` 처리 등)도 없다. 실제 Fusion에서 이 경로(CAM 제품이 아직 없는 문서)를 시험해 확인 필요. 대응 예: 전환 후 메인 스레드에서 `show_palette(url)`로 다시 띄우기, 또는 사용자에게 Manufacture를 한 번 열게 안내.
2. **모델 변경 전에 실행 중 명령을 끝내지 않음.** 매뉴얼(Threading): custom event 핸들러에서 모델을 만들거나 바꾸기 전에 `ui.activeCommand != 'SelectCommand'`면 `SelectCommand`를 실행해 현재 명령을 끝내라. `_apply`(bridge.py:366~)와 `_undo_apply`(bridge.py:610~)에는 이 처리가 없다(`activeCommand` 검색 결과 0건). 팔레트는 명령과 상관없이 떠 있으므로 사용자가 스케치 편집·다른 명령 대화상자를 연 상태로 '적용'을 누를 수 있다.
3. **되돌리기가 한 번에 안 됨.** 적용은 명령의 execute가 아니라 custom event 핸들러에서 직접 실행된다 (bridge.py:107-108 → 87). 매뉴얼(Commands/Transactions): 명령 밖 API 변경은 호출마다 되돌리기 항목이 따로 생긴다. NestKit에는 자체 '적용 되돌리기'(속성 태그 기반, bridge.py:596-)가 있어 보완되지만, 사용자의 Ctrl+Z 한 번으로는 적용 전체가 취소되지 않는다. 원하면 custom event 핸들러에서 숨은 명령 정의를 `execute()`하고 그 execute 핸들러에서 작업하는 방식으로 한 트랜잭션에 묶을 수 있다(단, 결과를 기다리는 구조 재설계 필요).
4. **팔레트가 옛 CEF 브라우저를 사용.** `ui.palettes.add(PALETTE_ID, "NestKit 네스팅", url, True, True, True, 1150, 780)` — 9번째 인자 `useNewWebBrowser`가 없어 기본값 False(CEF) (nestfusion/addin.py:117). 매뉴얼은 True를 강력 권장하고 CEF는 제거 예정. NestKit은 `fusionSendData`를 쓰지 않아 매뉴얼상 알려진 차이는 해당 없음. 다만 index.html의 `<input type="file">` 3개(demo/index.html:204, 221, 233) 등은 Qt 브라우저에서 동작을 따로 확인해야 한다.
5. **팔레트를 보이게 만든 뒤 도킹 상태 설정.** addin.py:117에서 `isVisible=True`로 만들고 118에서 `dockingState`를 바꾼다. 매뉴얼 예시는 안 보이게 만든 뒤 속성 설정 → `isVisible=True`. 기능 문제는 아니고 깜빡임 가능 정도.
6. **유틸리티 탭 버튼에 `isPromotedByDefault` 없음.** addin.py:98은 `isPromoted = True`만 설정. 솔리드 탭 쪽(addin.py:104-105)은 둘 다 설정. 매뉴얼 예시는 둘 다 설정. 영향은 작음.
7. **시간 초과 후에도 작업이 계속될 수 있음.** `runner.call`은 180초 후 `TimeoutError`를 내지만, 이미 메인 스레드에서 `_apply`가 돌고 있으면 job이 이미 꺼내진 상태라 모델 변경은 끝까지 진행된다 (bridge.py:73-76 vs 81-87). 사용자에게는 실패로 보이는데 모델은 바뀐 상태가 될 수 있다(아주 큰 적용에서만).
8. **기존 컨트롤 재사용.** start()는 옛 명령 정의는 지우지만(addin.py:82-84) 컨트롤이 이미 있으면 새로 만들지 않는다(addin.py:95-98, 102). 같은 세션에서 이전 stop()이 실패했다면 삭제된 정의를 가리키던 옛 컨트롤이 남을 수 있다. Fusion 재시작 시에는 UI가 초기화되므로(매뉴얼) 같은 세션에서만 생기는 드문 경우.
9. **stop()의 부분 실패.** addin.py:123-152는 팔레트/컨트롤/정의 삭제 단계에 개별 try가 없다(자체 패널만 try). 앞 단계에서 예외가 나면 서버(포트)·엔진 프로세스·custom event 해제가 건너뛰어진다. NestKit.py:31-34가 메시지만 보여 준다. 서버·runner 정리를 `finally`로 옮기면 안전.
10. 사소: `_CommandCreated.exec_handlers`가 버튼을 누를 때마다 쌓인다 (addin.py:166). 매뉴얼 예제도 같은 방식이라 문제라기보다 작은 누수.

### 해당 없음 / 참고
- `sendInfoToHTML`, `incomingFromHTML`, `fusionJavaScriptHandler`, `adsk.fusionSendData`: NestKit은 HTTP(fetch)로 통신하므로 쓰지 않는다. 따라서 "빈 문자열 반환은 오류", "Qt에서는 Promise" 규칙은 현재 해당 없음.
- 자동 시작: 매니페스트 `runOnStartup`은 소스에서 false(개발 빌드), 빌드 도구가 배포본에서 true로 바꾼다(tools/build_addin.py:102). 매뉴얼의 "애드인은 시작 시 자동 로드되어 run에서 버튼 생성" 패턴과 맞다.
- fusion360:// 프로토콜(웹에서 파일 열기)은 NestKit이 현재 쓰지 않는다.


---

### Fusion API 사용자 매뉴얼 요약 D — Custom Graphics · Canvases · Configurations

원문: `fusion_um/txt/CustomGraphics_UM.txt`, `Canvases_UM.txt`, `Configurations_UM.txt` (모든 줄 읽음).
표기: [페이지에 없음] = 매뉴얼이 말하지 않은 것. 추정은 "추정"이라고 적었다.

---

#### 1. Fusion Custom Graphics (사용자 그래픽)

### 개념
- 그래픽 창에 Fusion 개체가 아닌 것(해석 결과, 기호, 라벨 등)을 그리는 기능. Fusion에게는 의미 없는 "그림"일 뿐이고, 의미와 동작은 애드인이 책임진다.
- UI에 대응하는 명령이 없다. 저수준 그래픽(DirectX/OpenGL/WebGL과 비슷한 개념)이라 처음엔 배우기 어렵다.
- 종류: 저수준 = 삼각형(mesh), 선(lines), 점(point set). 고수준 = B-Rep 바디, 곡선(curve). 그리고 텍스트.
- Fusion 자체도 상자 하나를 삼각형 12개(면당 2개)와 선 12개로 그린다.

### 객체 모델
- `Component.customGraphicsGroups` (보통 루트 컴포넌트, 다른 컴포넌트도 가능) → 처음엔 비어 있음.
- `customGraphicsGroups.add()` → `CustomGraphicsGroup`. 모든 그래픽은 그룹 안에 만든다. 그룹 안에 그룹을 넣어 계층을 만들 수 있다.
- 모든 그래픽 타입은 `CustomGraphicsEntity`를 상속 → 색, 표시 여부(visibility), 깊이 우선순위(depth priority), 선택 가능 여부(selectability) 공통 지원. 그룹도 `CustomGraphicsEntity`다.
- 예제 공통 패턴: `if root.customGraphicsGroups.count > 0: root.customGraphicsGroups.item(0).deleteMe()` 후 `app.activeViewport.refresh()`. 그린 뒤에도 항상 `activeViewport.refresh()`를 부른다.
- 좌표 단위는 모델 공간 cm (예: (0,0,0),(4,0,0),(0,2,0) 삼각형 = x 4cm, y 2cm).

### 삼각형 메시 (`addMesh`)
- Fusion은 정확한 수학 곡면을 화면용 삼각형 메시로 바꿔 그린다. 확대 정도에 따라 삼각형 수를 바꾼다 = LOD(Level of Detail). 사용자 메시는 LOD가 자동이 아니다.
- 좌표: `adsk.fusion.CustomGraphicsCoordinates.create([x,y,z, x,y,z, ...])` (평평한 double 배열).
- 인덱스 목록: 정수 3개씩 = 삼각형 하나. 점을 재사용해 효율적. 빈 배열을 주면 좌표를 순서대로 3개씩 삼각형으로 쓴다.
- 법선: 꼭짓점마다 법선 벡터 하나. 법선 배열 + 법선 인덱스 배열(꼭짓점 인덱스와 같은 순서). 면에 수직이면 평평하게, 원래 곡면 법선이면 거친 메시도 매끈하게 보인다.
- 법선·법선 인덱스를 빈 배열로 주면 API가 삼각형마다 수직 법선을 자동 생성(평평한 음영).
- 시그니처: `group.addMesh(coords, vertexIndices, normals, normalIndices)`.
- 기존 바디의 화면 메시 재사용: `body.meshManager.displayMeshes.bestMesh` → `nodeCoordinatesAsDouble`, `nodeIndices`, `normalVectorsAsDouble`, `nodeCoordinates`.
- `coords.getCoordinate(i)` → Point3D. `vectorTo`, `crossProduct`로 법선 계산 가능.

### 선 (`addLines`)
- 시그니처: `group.addLines(coords, indices, isLineStrip)`.
- 일반 모드: 인덱스 2개 = 선 하나 (사각형 = 인덱스 8개).
- line strip(`True`): 첫 점에서 시작해 이후 점마다 앞 점과 이어진다. 육각형 = 인덱스 7개(닫으려면 첫 점을 끝에 다시 넣는다). 점이 많을 때 더 간단하고 효율적.
- 인덱스를 빈 배열로 주면 좌표 순서대로 쓴다 (예: `addLines(lineCoords, [], True)`).
- 속성: `weight`(굵기), 선 스타일, 스타일 적용 스케일, 색.

### 점 (`addPointSet`)
- `CustomGraphicsPointSet`: 같은 좌표 목록·같은 이미지를 쓰는 점들의 집합.
- `group.addPointSet(coords, indices, CustomGraphicsPointTypes.UserDefinedCustomGraphicsPointType, 'TestPoint.png')` — 사용자 정의 타입은 png 필요(예제는 .py와 같은 폴더). 크기 제한 없음.
- point cloud 타입은 미리 정해진 단순 점 — 점이 아주 많을 때 성능이 더 좋다.

### 텍스트 (`addText`)
- `group.addText(text, 'Arial', size, matrix)` — size는 cm. 위치·방향은 `Matrix3D`(좌표계)로 준다.
- `Matrix3D.create()` = 단위 행렬(원점, X/Y/Z 축). 임의 위치·회전은 `setWithCoordinateSystem(origin, x, y, z)` 또는 `matrix.translation = Vector3D`.
- 글자의 왼쪽 아래가 좌표계 원점, 글자는 X-Y 평면 위에서 +X 방향으로 쓰인다. 기본은 모델 공간 고정이라 뒤에서 보면 거꾸로 보인다(아래 billboarding으로 해결).
- 서식 코드(AutoCAD MTEXT 일부): `\L…\l` 밑줄, `\Hn;` 높이(cm) / `\Hnx;` 배율, `\O…\o` 윗줄(overstrike), `\Qn;` 기울기(도), `\Wn;` 폭 배율, `\Tn;` 자간 배율(0.75~4), `\P` 새 문단.
- 참고(내 판단): Python 문자열의 백슬래시 — raw 문자열(`r'...'`)을 쓰는 편이 안전.

### 고수준: B-Rep 바디 그래픽 (`addBRepBody`)
- 삼각형/선을 직접 계산하지 않아도 되고 LOD가 자동. 좌표·법선·인덱스를 Fusion이 만든다.
- 입력은 API로 접근 가능한 `BRepBody`. 다른 디자인의 바디도 가능.
- 제한: "현재는 Fusion에서 direct/parametric 모델링으로 만든 B-Rep 바디만" 가능하다고 적혀 있다. 문서 밖에서 만든 B-Rep은 "향후 지원". (`TemporaryBRepManager`로 만든 임시 바디가 되는지는 [페이지에 없음].)
- 반환 객체의 `transform`(Matrix3D)을 읽고 고쳐 다시 넣어 위치를 옮긴다 (예: `matrix.setCell(0, 3, ...)`로 X 이동).

### 고수준: 곡선 그래픽 (`addCurve`)
- 지원 기하: `Arc3D`, `Circle3D`, `Ellipse3D`, `EllipticalArc3D`, `Line3D`, `NurbsCurve3D`. 분할은 Fusion이 알아서.
- 선 그래픽과 같은 옵션: `weight`, 스타일, 스타일 스케일, 색.

### 색 (`entity.color`)
- 기본색: 메시 = 밝은 회색, 선·곡선 = 검정.
- 그룹에 색을 주면 그룹 안 개체에 적용. 개체에 직접 준 색이 그룹 색보다 우선.
- `color = None`이면 색 제거.
- 5가지 효과(모두 `CustomGraphicsColorEffect` 상속):
  1. `CustomGraphicsSolidColorEffect.create(Color)` — 음영 없는 단색(실루엣). 선·와이어프레임에 가장 적합. `adsk.core.Color.create(r,g,b,a)` 각 0~255, a=0 완전 투명 / 255 불투명.
  2. `CustomGraphicsBasicMaterialColorEffect.create(diffuse, ambient, specular, emissive, glossy, opacity)` — Phong 음영. 메시에 가장 흔히 쓰임. 외관 라이브러리 불필요. 예: glossy 60, opacity 1.0(실수).
  3. `CustomGraphicsAppearanceColorEffect.create(appearance)` — 외관 라이브러리의 Appearance. 먼저 문서에 있어야 함(`des.appearances.itemByName`, 없으면 `des.appearances.addByCopy(libAppearance, name)`; 라이브러리 = `app.materialLibraries.itemByName('Fusion Appearance Library')`). 텍스처도 됨.
     - 주의: 원문 예제는 `myCarbon`을 만들고 `myCherry`를 쓰는 변수명 오타가 있다.
  4. `CustomGraphicsVertexColorEffect.create()` — 꼭짓점별 색(메시만, 선 불가). `coords.colors = [r,g,b,a, ...]` (좌표마다 4개). 색이 삼각형 안에서 섞인다. 해석 결과·범례용.
  5. `CustomGraphicsShowThroughColorEffect.create(Color, opacity)` — 앞에 있는 다른 개체(사용자 그래픽·Fusion 바디 모두)를 투과해 보인다. 예: opacity 0.2.

### 추가 동작
- 기본: 위치·방향·크기 모두 모델 공간 (돌리고 확대하면 함께 변함).
- 방향(Billboarding): `CustomGraphicsBillBoard.create(anchorPoint3D)` → `entity.billBoarding = bb`. 스타일 `CustomGraphicsBillBoardStyles`:
  - `ScreenBillBoardStyle`(기본) — 항상 화면을 향함.
  - right reading — 뷰와 함께 돌지만 뒷면이 보이면 자동으로 뒤집혀 거꾸로 보이지 않음.
  - 지정 축 기준 right reading 변형도 있음.
- 크기(View scale): `CustomGraphicsViewScale.create(pixelScale, anchorPoint3D)` → `entity.viewScale`. 단위가 cm가 아니라 픽셀이 된다 (4cm 삼각형 + scale 50 = 200px). 확대/축소와 무관하게 같은 크기.
- 방향+크기 결합: 화면을 향하고 크기도 일정 → 모델 위 기호·라벨에 흔함.
- 위치(View placement): `CustomGraphicsViewPlacement.create(anchorPoint3D, ViewCorners.lowerRightViewCorner, Point2D(px 오프셋))` → `entity.viewPlacement`. 화면 모서리에 고정 (ViewCube가 이 방식). 범례처럼 위치·크기·방향 모두 뷰 기준으로 쓸 수 있다.

### 매뉴얼이 말하지 않는 것
- 사용자 그래픽이 문서에 저장되는지, 실행 취소(undo) 대상인지, 타임라인에 들어가는지 [페이지에 없음]. 다른 애드인의 그룹과 구분하는 방법도 [페이지에 없음] (예제는 무조건 `item(0)`을 지운다 — 다른 애드인 그룹을 지울 수 있음).

---

#### 2. Understanding Canvases in Fusion (캔버스)

### 이미지와 해상도
- 캔버스 이미지는 픽셀 이미지(SVG 같은 벡터 아님). 핵심은 크기(픽셀 수)와 해상도.
- 대부분의 이미지는 고유 해상도가 없다. 파일에 해상도(dpi)를 넣을 수 있는 형식: PNG(잘 안 씀), TIFF(인쇄용으로 흔함). GIF는 불가.

### UI로 캔버스 추가
- 파일에 해상도가 있어도 무시하고, 선택한 면에 맞게 크기를 맞춘다 → 해상도는 면 크기에 따라 임의로 정해짐.
- 구성 평면이면 평면의 표시 크기를 쓴다. 단, 기본 구성 평면(XY/YZ/XZ)은 물리 크기가 없어서 항상 긴 변 1.75cm, 모델 원점 중심으로 만든다.
- 우클릭 "Calibrate": 두 점과 거리를 넣어 축척을 맞춘다. Edit Canvas로 크기·이동·회전·뒤집기.

### API로 캔버스 추가
- `inp = root.canvases.createInput(imagePath, planarEntity)` → `root.canvases.add(inp)`. 기본값은 UI 명령과 같은 결과.
- 배치는 `inp.transform` = `Matrix2D`(3x3, 아래 행은 미사용). 1열 = X축 벡터, 2열 = Y축 벡터, 3열 = 원점. 단위 행렬 = 평면 좌표계와 같음.
- `Matrix2D.create()` + `setWithCoordinateSystem(Point2D origin, Vector2D x, Vector2D y)`, `getAsCoordinateSystem()` → (origin, xDir, yDir).
- X·Y 벡터는 서로 수직이어야 한다. 아니면 이미지가 기울어진다(skew).
- 회전: 45° 예 X=(0.707,0.707), Y=(−0.707,0.707).
- 크기 = 벡터 길이. 단위 행렬이면 어떤 이미지든 1cm×1cm 정사각형으로 늘어난다 → 종횡비를 직접 맞춰야 함.
- 종횡비 얻는 쉬운 법: `createInput`의 기본 행렬이 종횡비를 반영하므로 `xDir.length / yDir.length`. 원하는 폭 W(cm)로 X=(W,0), Y=(0, W/종횡비).
- 뒤집기: `flipHorizontal()`/`flipVertical()`(CanvasInput, Canvas 둘 다). 편의 기능일 뿐 — X(또는 Y) 열 벡터 부호를 바꾸는 것과 같다 (`setCell(0,0,-…)`, `setCell(1,0,-…)`).
- 실제 축척: 폭(cm) = 픽셀/해상도(dpi) × 2.54. 예: 3276×2526px, 300dpi.
- 이미지 크기·dpi는 CanvasInput에서 얻을 수 없다 → Pillow(`Image.open(...).width/.height/.info['dpi']`). dpi가 없으면 사용자에게 묻는다.
- Pillow 설치: Fusion과 같은 버전의 독립 Python 설치(Fusion 내장 Python엔 pip 없음; 버전은 Text Command 창 Py 모드에서 `sys.version`) → 애드인 폴더에서 `pip install --target=.\library Pillow` → `from .library.PIL import Image`. 시스템 폴더 설치는 충돌 위험이 있어 비권장.
- 파일 대화상자: `ui.createFileDialog()`, `filter`, `showOpen()` → `DialogResults.DialogOK`.

### 평면 좌표계
- 캔버스는 항상 평면(구성 평면 또는 평면 BRepFace) 위. 행렬은 그 평면의 2D 매개변수 공간 기준.
- 구성 평면: `geometry`로 Plane. 원점 (0,0), X=(1,0), Y=(0,1). 화면에 그려진 평면 표시가 모서리에서 시작하든 중앙이든 Plane 정보가 맞다.
- BRepFace: 매개변수 범위(`face.evaluator.parametricRange()`)의 중심이 원점, U=X, V=Y. `face.isParamReversed`이면 X 방향을 뒤집는다.

---

#### 3. Configurations (구성)

### 개요
- 구성 표 = 행(구성 하나)과 열(제어 대상 하나). 제어 대상: 매개변수 값, 피처 억제, 개체 표시, 속성, 삽입된 다른 구성의 행.
- `Design.configurationTopTable` → `ConfigurationTopTable`("Top" 표). `Design.isConfiguredDesign`로 구성 디자인인지 확인.
- 열 종류:
  - `ConfigurationParameterColumn` — `.parameter`. 셀 값은 식 문자열(`expression`) 또는 `value`(DB 단위 double, 길이 cm). 예: "3"(디자인 기본 단위), "3 in", "5 in / 2"(value → 6.35), "Length * 0.75". value로 쓰면 식이 자동 생성.
  - `ConfigurationSuppressColumn` — `.feature`. 타임라인에서 억제 가능한 모든 것(피처, 스케치, 구성 기하, 조인트 등). 셀 `isSuppressed`(bool).
  - `ConfigurationVisibilityColumn` — `.entity`. 셀 `isVisible`(bool).
  - `ConfigurationInsertColumn` — `.occurrence`. 셀 `row` = 삽입된 구성 디자인의 Top 표 행.
  - `ConfigurationPropertyColumn` — `.parentProperty`. 셀 `value`(문자열).
  - `ConfigurationThemeColumn` — 테마 표 참조(아래).
- UI는 속성 열을 별도 탭에 보여주지만 API는 한 표에 담는다. 열을 돌면 속성 열이 먼저 나오고 나머지는 CONFIGURATION TABLE 대화상자 순서.
- 열 공통: `title`, `index`, `getCell(rowIndex)`, `getCellByRowName(name)`, `getCellByRowId(id)`. 행에서: `row.getCellByColumnIndex(col.index)`.
- `app.log(...)`로 TEXT COMMANDS 창에 출력.

### 만들기·편집
- `topTable = des.createConfiguredDesign()` — 디자인을 구성 디자인으로 변환. "Component Name", "Part Number", "Description" 속성 열과 기본 이름의 행 1개가 자동 생성.
- 열 추가: `topTable.columns.addParameterColumn(param)` (`des.allParameters.itemByName`), `addSuppressColumn(feature)` (`rootComponent.features.itemByName`), `addVisibilityColumn(entity)`, `addInsertColumn(occurrence)`.
- 새 열의 셀은 현재 값으로 자동 채워진다.
- 행: `rows.item(0).name = ...`, `rows.add('이름')` (셀은 기본값으로 자동 생성).
- 삽입 열 셀 지정: `occ.configuredDataFile` → `DataFile.configurationTable` → `rows.itemByName('Small')` → `cell.row = 그 행`. 열리지 않은 클라우드 파일의 표는 읽기(조회)만 가능, 수정 불가.

### 테마 표
- 5종: `ConfigurationCustomThemeTable`, `ConfigurationAppearanceTable`, `ConfigurationMaterialTable`, `ConfigurationSheetMetalRuleTable`, `ConfigurationPlasticRuleTable`. 만들면 Top 표에 `ConfigurationThemeColumn`이 생기고, 각 셀이 테마 표의 어느 행을 쓸지 정한다.
- 사용자 정의 테마 표: `topTable.customThemeTables.add(columns)` — 지정한 열을 하위 표로 옮김. 개수 제한 없음. Top 표처럼 열·행 편집 가능. 단 다른 테마 표를 참조할 수 없다(참조는 Top 표만).
- 나머지 4종: 디자인당 1개, 한 종류 열만. 재질/외관 표를 만들면 루트 컴포넌트 열이 자동으로 들어가고, 추가한 열은 항상 두 번째 열.
- 재질 예: `topTable.materialTable.columns.add(body)`, `materialTable.rows.add('Gold')`, 셀 `.material = 라이브러리 재질`, Top 표 쪽은 `materialTable.parentTableColumn.getCell(i).referencedTableRow = materialTable.rows[k]`.
- 첫 행은 모든 테마 표에서 현재 디자인 값으로 자동 생성.

### 피처 측면(Feature Aspects)
- 특정 피처의 세부 항목(나사산 정보, 조인트 스냅 위치·정렬 등)을 열로 제어.
- `columns.addFeatureAspectColumn(threadFeat, ConfigurationFeatureAspectTypes.ThreadModeledFeatureAspectType)` → 셀 `ConfigurationFeatureAspectBooleanCell.value`.
- `columns.addThreadTypeColumns(threadFeat, ConfigurationThreadColumns.ThreadType_Size_Designation_ClassColumns)` → 열 배열(type, size, designation, class 순서). 셀 `ConfigurationFeatureAspectStringCell.value`.
- 규칙: type을 정의하면 size·designation·class 모두 필요. type을 피처에 맡기면 size·designation·class 필요; type+size 맡기면 designation·class; type+size+designation 맡기면 class만.
- 값은 문자열이고 넣을 때 검증된다. 유효 값 찾기: 수동으로 나사산을 만든 뒤 `threadFeat.threadInfo.threadType/threadSize/threadDesignation/threadClass` 출력.

### 행 활성화
- `topTable.rows.itemByName('Size 3').activate()` = 브라우저에서 활성 구성 선택과 같다.
- 이름은 사용자가 바꿀 수 있어 불안정. ID(예: GUID 문자열)는 자동 할당되고 바뀌지 않음 → `itemById`로 찾기가 안정적.

### 어셈블리에 구성 삽입
- 데이터 API: `DataHub`/`DataProject`/`DataFolder`/`DataFile`. `DataFile.isConfiguredDesign`(구성 디자인인가), `DataFile.isConfiguration`(특정 행을 나타내는, Fusion이 만든 파일인가), `DataFile.configurationTable`(열지 않은 파일은 조회 위주 제한).
- `occs.addFromConfiguration(row, Matrix3D)`로 해당 행을 occurrence로 삽입. 구성 디자인은 열려 있지 않아도 된다.
- 제약: UI에서는 더 이상 필요 없지만 API는 occurrence 삽입 전 문서를 저장해야 한다(임시 제약). 예제: `ui.createCloudFileDialog()` → `showSave()` → `newDoc.saveAs(filename, folder, desc, '')`.
- `occurrence.preciseBoundingBox`로 크기를 재서 격자로 배치하는 예제.
- 현재 릴리스에서 "쓰기"로 볼 수 있는 기능은 구성 삽입 정도라고 설명.

---

#### NestKit 관련

코드 확인 범위: `nestfusion/addin.py`, `bridge.py`, `camsetup.py`, `geom.py`, `results.py`, `fusion_addin/NestKit.py` (전부 읽음). 현재 코드에는 custom graphics, canvas, configuration 관련 호출이 하나도 없다(grep 확인).

### A. Custom graphics로 "적용 전 3D 미리보기"
현재 적용(`_apply`)은 바로 실제 모델을 만든다: 컴포넌트 추가(`bridge.py:397`), 기본 피처 편집(`bridge.py:428-429`), 원판 상자 바디(`bridge.py:445-456`), 파트 복사 바디(`bridge.py:459-480`), 파일 파트 스케치+돌출(`bridge.py:495-506`, `908-949`). 되돌리기는 속성 표시 기반(`bridge.py:406-414`, `610-638`). 미리보기는 이 무거운 경로 없이 가능하다.

- 원판: 사각형 하나 = `addMesh`(삼각형 2개, 인덱스 `[0,1,2, 0,2,3]`) 또는 윤곽만 `addLines(..., True)` line strip(닫으려면 첫 점 반복). 위치·크기는 적용과 같게: 원판은 +X로 `width + SHEET_GAP_MM` 간격(`bridge.py:381-385`), 두께는 z = −t ~ 0(`bridge.py:449-452`). 단위 변환 mm→cm(/10) 필수.
- Fusion 바디 파트: `addBRepBody(body)` 후 `graphicBody.transform = Matrix3D`. 행렬은 적용과 똑같이 `placement_matrix(...)` 16값을 `setCell`로 채우면 된다(`bridge.py:471-476`, `geom.py:80-101`). 소스 바디는 `_resolve`로 찾는다(`bridge.py:345-355`). 결과 컴포넌트 occurrence는 단위 행렬로 추가되므로(`bridge.py:397`) 루트에 그린 미리보기와 실제 적용 좌표가 같다.
  - 주의: 매뉴얼은 "Fusion에서 모델링한 바디만" 지원한다고 함. 사용자가 고른 원본 바디는 해당되지만, `TemporaryBRepManager` 임시 바디(`bridge.py:426`, `477-478`)를 넘기는 것은 [페이지에 없음] → 원본 바디 + transform 방식을 써야 한다.
- 파일(DXF/SVG)·스케치 파트: 바디가 없으므로 `part["outer"]`/`holes` 링을 회전·이동한 점(`_placer`, `bridge.py:863-874`와 같은 계산)으로 `addLines` line strip. 채움이 필요하면 삼각분할이 필요하다(구멍 있는 다각형 → 직접 삼각분할해야 함, 매뉴얼에 다각형 채우기 API 없음).
- 색·투명: 원판은 지금 `opacity = 0.1`(`bridge.py:45`, `488-493`). 미리보기에선 `Color.create(r,g,b,a)` 알파나 `BasicMaterialColorEffect`의 opacity로 같은 느낌을 낼 수 있다. 파트를 원판 너머로 보이게 하려면 `ShowThroughColorEffect`. 시트별/파트별 색 구분은 개체 색으로(그룹 색보다 우선).
- 파트 번호: 지금은 실제 스케치 텍스트로 각인(`bridge.py:781-818`). 미리보기용은 `addText` + right-reading billboard 또는 `viewScale`(픽셀 고정 크기)이 가볍다. 범례(원판 수·이용률)는 `viewPlacement`로 화면 모서리 고정.
- 스레드: 모든 Fusion API 호출은 메인 스레드에서만(`bridge.py:1-5`). 미리보기도 `runner.call(...)`(`bridge.py:67-79`)로 돌려야 하고 끝에 `app.activeViewport.refresh()`.
- 정리(위험): `addin.stop()`(`addin.py:123-152`)은 팔레트·버튼·서버만 정리한다. 미리보기 그룹을 만들면 여기와 "적용" 직전, 문서 전환 시 직접 지워야 한다. 매뉴얼 예제처럼 `customGraphicsGroups.item(0)`을 지우면 다른 애드인 그룹을 지울 수 있으니 만든 그룹 객체를 `_state`에 보관해 그것만 `deleteMe()`할 것. 저장·undo 여부는 매뉴얼에 없으니 실제로 확인 필요.
- 선택 간섭: 미리보기 개체는 선택 불가(selectability)로 두는 게 좋다. `_selection_parts`는 BRepBody/Face/Occurrence/Component/Profile/Sketch만 캐스팅하므로(`bridge.py:151-170`) 그래픽이 선택돼도 파트로 섞이진 않지만, 사용자 혼란을 막으려면 끄는 편이 낫다.

### B. Configurations가 바디 읽기에 주는 영향
- 현재 코드는 `isConfiguredDesign`를 확인하지 않는다(grep 결과 없음).
- 선택 시점 스냅숏(위험): `_body_to_part`가 선택 순간의 면 좌표계·minx/miny·두께·재질을 저장한다(`bridge.py:297-299`, `308-318`). 적용은 나중에 `_resolve`(`bridge.py:345-355`)로 바디를 다시 찾아 저장된 frame으로 변환한다(`bridge.py:471-478`). 사용자가 그 사이 활성 구성 행을 바꾸면(매개변수·억제·재질 열) 바디 형상·두께·재질이 달라져도 저장된 값으로 배치된다 → 위치 어긋남·잘못된 두께 그룹(추정; 행 전환이 같은 BRepBody 객체를 유지하는지는 매뉴얼에 없음). 억제 열로 바디가 사라지면 `_resolve`가 None → "원본 바디를 찾지 못해 건너뜀"(`bridge.py:467-470`, `550-551`).
  - 대응안: 선택 때 `design.isConfiguredDesign`이면 활성 행 이름/ID를 source에 기록하고, 적용 때 다르면 경고. 행은 이름이 아닌 ID로 비교(이름은 사용자가 바꿈).
- 재질: 구성의 재질 테마 표는 행마다 바디 재질을 바꾼다. NestKit은 `body.material.name`을 선택 때 한 번 읽는다(`bridge.py:317`) → 행을 바꾸면 재질 정보가 낡는다.
- 두께: 두께가 구성 매개변수 열이면 OBB 두께(`bridge.py:297-299`)도 행마다 다르다. 판재 규칙 테마 표(SheetMetalRuleTable)도 두께에 영향 가능(추정).
- 구성 디자인에 결과 쓰기: 적용은 새 컴포넌트/기본 피처/스케치/돌출을 만든다(`bridge.py:397`, `428`, `495-506`). 구성 디자인에서 새 피처가 모든 행에 어떻게 반영되는지는 매뉴얼에 없음 → 실제 테스트 전까지는 구성 디자인에서 적용 시 경고를 띄우거나, 결과는 별도 문서에 만드는 것을 권장.
- 여러 구성을 한꺼번에 네스팅(기능 아이디어): `DataFile.configurationTable` 행마다 `occs.addFromConfiguration(row, matrix)`로 삽입하면 사이즈별 부품을 한 문서에 모을 수 있다. 이렇게 삽입된 occurrence를 선택하면 `_selection_parts`가 `occ.bRepBodies`를 읽고(`bridge.py:163-164`) `nativeObject`로 컴포넌트 좌표로 바꾼다(`bridge.py:263-265`) — 기존 경로로 읽힐 것(추정). 단 API는 삽입 전 문서 저장이 필요(매뉴얼의 임시 제약).

### C. Canvas
- 직접 연관은 작다. 가능한 쓰임:
  - 결과 그림(팔레트가 그린 배치도 PNG)을 XY 평면에 1:1 캔버스로 깔기: X=(원판폭cm,0), Y=(0,원판높이cm)인 `Matrix2D`로 정확한 크기. 단 이건 문서에 남는 개체(추정)라 미리보기 용도로는 custom graphics가 낫다.
  - 스캔 도면을 정확한 축척으로 깔고 스케치로 따라 그린 뒤, 기존 스케치 파트 경로(`bridge.py:186-229`)로 네스팅.
- Pillow가 필요하면 매뉴얼 권장처럼 애드인 폴더에 `pip install --target`. NestKit은 이미 `<애드인>/lib`를 `sys.path`에 넣는다(`NestKit.py:12-14`) → 거기에 설치하면 된다(`from .library.PIL` 방식 대신).
- 기본 구성 평면에 기본값으로 만들면 긴 변 1.75cm라 원판 크기와 전혀 안 맞는다 → 반드시 transform을 지정.


---

### Fusion API 사용자 매뉴얼 요약 E — CAM

대상 페이지: CAMIntroduction, CAMParameters, CAMLibraries, FeatureRecognition, CAMTransitioningToMachineAvoid, MFGDMAPI.
모든 줄을 읽고 정리했다. 뒤에 "NestKit 관련" 절이 있다.

---

#### 1. Introduction to the CAM API (CAMIntroduction_UM)

### 라이브러리와 제품
- CAM 기능은 `adsk.cam` 모듈에 있다. Python은 `import adsk.core, adsk.fusion, adsk.cam`.
- C++은 `CAMAll.h`로 전부 포함할 수 있지만, 필요한 헤더만 넣는 편이 효율적이다.
- 문서는 여러 "제품(product)"을 담는다. Design 제품은 항상 있다. CAM 제품은 사용자가 Manufacture 작업공간에 한 번 들어가야 생긴다.
- CAM 제품 얻기: `doc.products.itemByProductType('CAMProductType')`. 예제는 없으면 `None`을 검사한다.
- Manufacture 작업공간이 활성이면 `adsk.cam.CAM.cast(app.activeProduct)`로도 얻는다. 결과가 None이면 작업공간이 활성이 아닌 것으로 판단할 수 있다.

### 객체 모델
- `CAM.setups` → `Setups` 컬렉션. 셋업 안에 `operations`, `folders`, (패턴). 폴더·패턴 안에도 operations/folders/patterns이 들어간다. 브라우저 트리와 같은 구조다.
- `item(i)` 또는 `itemByName('Setup1')`로 찾는다. `setup.folders.itemByName`, `folder.operations.itemByName`도 있다.
- `setup.allOperations`는 셋업 아래 모든 작업.

### 셋업 만들기
- 설계 API의 피처 생성과 같은 패턴: `setups.createInput(adsk.cam.OperationTypes.MillingOperation)` → `SetupInput` → 설정 → `setups.add(input)`.
- 대부분 설정은 CAM 파라미터(`setupInput.parameters`)로 한다.
- 모델 지정 예: `camOcc = cam.designRootOccurrence; setupInput.models = [camOcc.bRepBodies[0]]` — 모델 바디를 CAM 제품의 `designRootOccurrence`에서 가져온다.
- 원점 예:
  - `wcs_origin_mode` (Choice) 값 `'modelPoint'`
  - `wcs_origin_boxPoint` (Choice) 값 `'top center'`
  - 설정법: `param.value` → `ChoiceParameterValue`, `.value = '...'`.
- 프로그램 주석: `job_programComment` → `param.value.value = '...'`.

### 작업(Operation) 만들기
- `setup.operations.createInput('<strategy>')` → `OperationInput` → `setup.operations.add(opInput)`.
- strategy는 문자열이다. 라이선스·확장에 따라 사용 가능한 목록이 다르다.
- 목록 확인: `setup.operations.compatibleStrategies` (각 항목 `.title` 등). TEXT COMMANDS 창(Py)에서 `app.activeProduct.setups[0].operations.compatibleStrategies` 실행.
- 예(scallop):
  - `stepover.expression = '0.1 in'`
  - `overrideModel.expression = 'true'`, `includeSetupModel.expression = 'false'` (지금은 deprecated 경로 — 5절 참고)
  - `opInput.tool = cam.documentToolLibrary.item(0)` (문서 공구 라이브러리)
  - 면 선택: `opInput.parameters.itemByName('model').value` → `GeometrySelection`/CadObject, `.value = [faces]`
  - `cam.generateToolpath(op)`

### 툴패스 생성
- `cam.generateAllToolpaths(skipValid: bool)` — True면 유효한 것은 건너뛰고 무효한 것만 재생성.
- `cam.generateToolpath(x)` — x는 작업 하나, 작업 컬렉션, 셋업, 셋업 컬렉션(폴더·패턴도 가능).
- **비동기**다. 호출은 즉시 돌아오고 `GenerateToolpathFuture`를 준다. 작업 수, 완료 수, 완료 여부를 이 객체로 확인한다.

### NC 포스트
- `adsk.cam.PostProcessInput.create(programName, postConfig, outputFolder, units)`.
  - `postConfig = cam.genericPostFolder + '/' + 'fanuc.cps'`
  - `units = adsk.cam.PostOutputUnitOptions.DocumentUnitsOutput`
  - `postInput.isOpenInEditor = True`
- `cam.postProcessAll(postInput)` 또는 `cam.postProcess(opOrSetupOrCollection, postInput)`.
- 포스트 전에 `operation.hasToolpath` 확인.
- 포스트 속성: `adsk.core.NamedValues.create()`에 `add("showSequenceNumbers", adsk.core.ValueInput.createByBoolean(False))` → `postInput.postProperties = ...`. 이름은 포스트 프로세서(.cps)에 정의된 그대로여야 한다.

### 셋업 시트
- `cam.generateAllSetupSheets(format, folder, openAfter)`, `cam.generateSetupSheet(op, format, folder, openAfter)`.
- `adsk.cam.SetupSheetFormats.HTMLFormat`. `ExcelFormat`은 Mac 미지원.

---

#### 2. Introduction to CAM Parameters (CAMParameters_UM)

### 개념
- CAM 객체는 속성·메서드가 적다(Operation 약 25개). 대화상자 설정은 거의 전부 `CAMParameters` 컬렉션으로 노출된다.
- `parameters`는 Setup, Operation, CAMFolder, CAMPattern(그리고 Tool)에 있다. `itemByName('이름')`.
- 이름 찾기:
  - 대화상자에서 **Shift를 누른 채 입력란에 마우스를 올리면** 파라미터 이름과 (Choice면) 내부 값 목록이 보인다.
  - Fusion 동봉 샘플 애드인 **CAM_API_Utilities** → Manufacture의 INSPECT 패널에 "Export Parameters", "List Operation Types" 명령 추가. 셋업/작업/공구의 파라미터와 현재 값을 텍스트 파일로 덤프. "편집 가능한 것만" 옵션 있음.
- 편집 불가 파라미터 두 종류:
  1. 그룹을 켜는 체크박스가 꺼져 있음(숨겨져도 존재함).
  2. 식에서 참조하라고 모든 작업에 복사된 값(예: `tool_diameter`는 공구 소유, 작업에서 읽기 전용). 기본 `finishingStepover` 식이 `tool_diameter * 0.1`인 식.

### 값 설정 두 방법
- `param.value` (ParameterValue 하위형) — **API에서 보통 권장**.
  - 단위가 문서 사용자 단위와 무관하게 고정(길이 cm). 변환이 필요 없다.
  - 값을 넣으면 기존 식은 단순 값으로 **대체된다**.
- `param.expression` (항상 문자열) — 단순 값보다 복잡할 때.
  - UI에 입력하는 문자열과 같다. **CAM 문서 단위**로 평가된다("2" → 단위가 mm면 2 mm).
  - 예: `tool_dia / 2`, `tool_diameter > 5 ? 2mm : 1mm`, `Math.abs(tool_dia - tool_stepover)`.

### 값 타입
- `BooleanParameterValue`: 체크박스. `expression = 'true'` 또는 `value = True`. 예: `bothWays`.
- `IntegerParameterValue`: 정수.
- `StringParameterValue`: expression은 **작은따옴표로 감싼** 문자열(`"'name'"`), value는 따옴표 없는 문자열. 예: `job_programName`.
- `FloatParameterValue`: 가장 흔함. 모든 단위 종류.
- `ChoiceParameterValue`: 드롭다운. expression은 작은따옴표 문자열(`"'flood mist'"`), value는 **내부 이름** 문자열(`'flood mist'`). Shift-호버로 화면 이름 옆 내부 이름 확인. 예: `tool_coolant`.

### CAM API 단위 (Design API와 일부 다름)
- 길이 cm, 각도 **도(deg)**, 선속도 **mm/min**, 회전속도 rpm, 시간 s, 무게 kg, 동력 W, 유량 l/min, 면적 cm², 부피 cm³, 온도 °C.

### 기하 선택
- `CadObjectParameterValue`: 설계 형상을 그대로 사용(면·바디 리스트). 예: scallop의 `model`. `value`를 받아 리스트에 append 후 다시 대입.
- `CadContours2dParameterValue`: 2D 윤곽. `getCurveSelections()` → `CurveSelections` → `createNew...Selection()` → 설정 → **`applyCurveSelections(curveSelections)`로 되돌려 적용**. 한 파라미터에 여러 종류 선택을 섞을 수 있다. "Sketch Profiles"만 API 미지원.
  - 파라미터 이름은 작업마다 다르다: 2D Contour `contours`, Face `stockContours`, 2D Pocket `pockets`.
- `ChainSelection`:
  - UI와 달리 **자동 체인 연결이 없다**. 곡선을 **연결 순서대로** 전부 넣어야 한다. 도움: `Component.createOpenProfile`, `BRepEdge.tangentiallyConnectedEdges`, B-Rep 위상.
  - **첫 곡선이 절삭 쪽을 정한다.** 곡선의 자연 방향(매개변수 증가 방향)을 보고 섰을 때 **공구는 오른쪽**. 반전하면 반대쪽.
  - 속성: `isOpen`, `isReverted`(본문에선 "isReverse"라 썼지만 코드는 `isReverted`), `inputGeometry = [edges]`.
  - 예: 면의 `loops` 중 `isOuter` 루프의 edges로 닫힌 체인.
- `FaceContourSelection`: 항상 닫혀 있고 안/밖이 분명해 체인보다 간단. `isSelectingSamePlaneFaces`, `loopType = adsk.cam.LoopTypes.AllLoops`, `sideType = adsk.cam.SideTypes.StartOutsideSideType`, `inputGeometry = [face]`.
- `PocketSelection`: 포켓 바닥면을 선택. `isSelectingSamePlaneFaces`, `inputGeometry`.
- `PocketRecognitionSelection`: 바디 또는 셋업 모델로 포켓 자동 인식. `isSetupModelSelected`, `areHolesIncluded`, `minimumHoleDiameter`, `minimum/maximumCornerRadius`, `minimum/maximumPocketDepth` (cm). 연관성은 파라미터와 바디 전체 단위뿐. 특정 포켓 제외 불가. 형상이 바뀌면 인식 개수도 바뀔 수 있다.
- `SilhouetteSelection`: 바디 실루엣. `isSetupModelSelected`, `loopType`, `inputGeometry = [body]`.
- Machine/Avoid 선택(`checkSurfaceSelectionSets`, `CadMachineAvoidGroupsParameterValue`):
  - 두 종류 그룹: 직접 선택 그룹(`MachineAvoidDirectSelection`, UI와 같음)과 기본 그룹(`MachineAvoidDefaultSelection`, 작업 파라미터에서 자동 생성, 속성만 변경 가능·형상 수정 불가).
  - 모드가 Machine이면 `radialOffset/axialOffset` = 남길 스톡, Avoid면 = 여유(clearance), Fixture면 고정구 여유.
  - `getMachineAvoidGroups()` → 편집 → `applyMachineAvoidGroups(groups)`.
  - `sync()`: 셋업 모델·고정구 변경을 기본 그룹에 반영. **`applyMachineAvoidGroups` 전에 부르면 안 된다**(임시 편집이 덮어써짐).
  - 예제: `adsk.cam.Tool.createFromJson(json)`, `operationInput.tool = tool`, `operationInput.toolPreset = tool.presets.item(1)`, 작업 `'parallel'`, `defaultGroup(adsk.cam.DefaultGroupType.Model_GroupType)`, `MachiningMode.Machine_MachiningMode / Avoid_MachiningMode`. 셋업 모델을 `cam.manufacturingModels.item(0).occurrence.childOccurrences...`에서 가져오고 `ui.workspaces.itemById('CAMEnvironment').activate()`로 작업공간을 연다.
- `CAMArrangeParameterValue`: 적층(additive) arrange 작업의 `arrangeTargets`. `getArrangeSelections()` → `createNewArrangeSelection()` → `inputGeometry`(Occurrence), `priorityType`(`ArrangePriorityTypes.VeryHighArrangePriorityType` 등), `customRotationX/Y/Z` + `isUsingCustomRotationX/Y/Z`, `customQuantity` + `isUsingCustomQuantity` → `applyArrangeSelections`. isUsingCustom이 False면 작업의 전역 옵션을 쓴다.

---

#### 3. Introduction to CAM Libraries (CAMLibraries_UM)

- 라이브러리 종류: 공구, 머신, 템플릿, 포스트, 프린트 설정. 개념은 공통.
- **라이브러리 항목은 참조가 아니라 데이터 복사본**이다. Operation 객체는 문서 속 실물을 가리키지만, `Tool` 객체는 라이브러리 데이터의 임시 사본이다. 사본을 고쳐도 라이브러리는 안 바뀐다.
- 모든 작업이 쓰는 공구는 **문서 공구 라이브러리**에 있어야 한다. 작업에 공구를 지정하면 문서에 복사된다. 같은 값의 공구가 이미 있으면 새로 만들지 않고 재사용한다.
- 문서 밖 라이브러리는 `adsk.cam.CAMManager.get()` → `libraryManager.toolLibraries` 등으로 접근(문서 없이도 가능).
- 위치: Fusion 라이브러리, 벤더 라이브러리, 개인(로컬·클라우드), 문서 라이브러리. 폴더·라이브러리는 `URL` 객체로 지정.
  - `toolLibs.urlByLocation(adsk.cam.LibraryLocations.LocalLibraryLocation)`
  - `toolLibs.childFolderURLs(url)`, `toolLibs.childAssetURLs(folderURL)`, `url.leafName`
  - `toolLibs.toolLibraryAtURL(libURL)` → 반복하면 Tool. `tool.parameters.itemByName('tool_description').value.value`.
- 쿼리: `toolLibs.createQuery(LibraryLocations.X)` (라이브러리 하나 안에서도 가능) → `query.criteria.add('tool_description', ValueInput.createByString(...))` → `query.query()` → 결과 `[i].tool`.
  - 공구의 어떤 파라미터로도 검색 가능. 이름 뒤에 `.min`/`.max`를 붙여 범위 지정(`tool_cornerRadius.min`).
  - 길이는 cm: `tool_diameter`에 `0.25 * 2.54`.
  - `LibraryLocations.Fusion360LibraryLocation`은 Fusion 기본 라이브러리.

---

#### 4. Feature Recognition in CAM (FeatureRecognition_UM)

### 구멍 인식
- `adsk.cam.RecognizedHole.recognizeHoles(bodies)` → 평면 목록. `adsk.cam.RecognizedHoleGroup.recognizeHoleGroups(bodies)` → 시그니처가 같은 구멍끼리 묶은 그룹. 입력은 바디 배열. 방향과 무관하게 모든 구멍을 찾는다.
- 세그먼트 종류: 원기둥, 평면, 원뿔, 토러스 (`adsk.cam.HoleSegmentType.HoleSegmentTypeCylinder/Flat/Cone/Torus`). 위에서 아래 순서.
- 같은 구멍 = 세그먼트 수·방향이 같고 각 세그먼트의 형상·치수가 같음.
- 속성: `group.count`, 반복으로 `RecognizedHole`, `hole.segmentCount`, `hole.segment(i).holeSegmentType`.
- **CAM 작업공간을 켜지 않고 Design에서도 쓸 수 있다.**

### 포켓 인식
- UI의 "Pocket Recognition"(2D Pocket/Contour/Chamfer의 선택 옵션)은 API의 `createNewPocketRecognitionSelection`과 같다(최소·최대 코너 반경, 최소·최대 깊이, 공구 방향).
- 더 일반적인 API: `RecognizedPockets` — 주어진 공구 방향에서 접근 가능한 모든 포켓. **안전성(갉아먹기 방지) 검사를 하지 않는다.** UI 결과는 안전한 경우로 일부러 제한되어 있다.
- 인식 가능: 공구 방향과 평행한 수직 벽, 닫힌 섬(높이 달라도), 관통 포켓(바닥 없음), 바닥 모서리 필렛·챔퍼·날카로운 코너·혼합, 열린 윤곽(벽이 끊긴 포켓), 윗모서리 필렛·챔퍼, 중첩 포켓.
- 인식 불가: 보스(boss), 구배(기울어진) 벽 포켓.
- 사례: 섬보다 낮은 섬이 있으면 두 포켓(위 얕은 것 + 아래 섬 있는 것)으로, 관통 슬롯이 있으면 얕은 포켓 + 관통 포켓 두 개로, 중첩 포켓은 너비 우선(breadth-first)으로 두 개. 바닥이 일부만 있으면 평바닥으로. 섬이 더 높아도 같은 포켓으로 보고.
- 필터 속성(`RecognizedPocket`): `boundaries`(여러 개), `islands`(여러 개), `depth`, `isThrough`, `isClosed`, `bottomType`(Flat, Through, Chamfer, Fillet, Other). 윗모서리 필렛/챔퍼 여부를 나타내는 값은 없다.
- 응용: 섬 없는 단순 포켓, 관통, 섬 있음, 깊이 범위. 경계 곡선을 분석해 슬롯, 최소 곡률 반경 이상, 최소 폭·면적 등.
- 다단 포켓: 윤곽은 항상 평면. 깊이가 일정한 수평 슬라이스로 나누고, 윤곽은 슬라이스 바닥 평면에, depth는 슬라이스 두께.
- **연관성 없음**: 결과는 `Curve3DPath`(일시 형상)이지 B-Rep이 아니다. 모델 모서리와 대응이 없을 수 있다(필렛·챔퍼·섬·중첩에서 특히).
  - 작업에 쓰려면 곡선의 꼭짓점으로 `findBRepUsingPoint` 해서 인접 BRepFace를 찾아 `PocketRecognitionSelection`/선택에 쓰거나(일부 유형은 안 됨),
  - 결과 곡선으로 스케치를 만들어 `SketchSelection`에 쓴다. "Hole and Pocket Recognition Sample" 참고.
- UI 방식도 "이 포켓 제외"가 불가 — 모델이 바뀌면 전체를 다시 계산하기 때문.

---

#### 5. Model Override → Machine Avoid Surface Groups (CAMTransitioningToMachineAvoid_UM)

- 레거시: `overrideModel`, `includeSetupModel`, `model`(`CadObjectParameterValue`, 2014년). **곧 제거 예정(deprecated)**. Fusion에 "Model override to be deprecated in forthcoming release" 경고(MFG-DEPRECATE-MODEL-OVERRIDE).
- 신규: `checkSurfaceSelectionSets`(`CadMachineAvoidGroupsParameterValue`, 2022년 10월, CAM-39723).
- 장점: 상호 배타적인 여러 그룹, 기본 그룹(Model, Fixture, Drive, Floor, Wall 등), 그룹별 모드(Avoid, Machine, Gouge(Ignore), Fixture), 그룹별 radial/axial/combined 오프셋.
- Model 기본 그룹(`DefaultGroupType.Model_GroupType`) = 셋업 모델 + (전환기 동안) model override 선택. override를 바꾸면 Model 그룹이 자동 갱신된다.
- 코드 패턴:
  - `groups = param.getMachineAvoidGroups()`
  - `g = groups.createNewMachineAvoidDirectSelectionGroup()`; `g.machineMode = adsk.cam.MachiningMode.Avoid_MachiningMode`; `g.radialOffset`, `g.axialOffset`; `g.inputGeometry = [faces]`; `g.machineOverHoles = True`(캡핑 면)
  - `groups.defaultGroup(DefaultGroupType.Model_GroupType)` / `Fixture_GroupType` — None일 수 있어 검사.
  - **`param.applyMachineAvoidGroups(groups)` 필수.** 안 부르면 편집이 조용히 버려진다.
- 시나리오:
  1. 셋업 모델 + 캡핑 면 → Machine 사용자 그룹(`machineOverHoles=True`).
  2. 셋업 모델 대신 다른 형상 → 대체 형상을 Machine 사용자 그룹, Model 기본 그룹은 `Gouge_MachiningMode`.
  3. 모델 형상 읽기 → `setup.models` 또는 Model 기본 그룹의 `inputGeometry`(읽기 전용). 둘을 동등하게 취급.
- 체크리스트: 영향 작업 식별(Parallel, Scallop, Pocket, Adaptive, Steep and Shallow 등) → 전략이 `checkSurfaceSelectionSets`를 노출하는지 확인 → 매핑 → `model.value` 쓰기 중단 → 기본 그룹 설정 → 매 묶음마다 apply → 셋업 변경 시 apply **후** `groups.sync()` → 재생성·검증 → 레거시 코드 삭제.
- 주의:
  - 기본 그룹 `inputGeometry`는 읽기 전용. 추가 면은 사용자 그룹으로.
  - 오프셋 의미: Avoid=여유, Machine=남길 스톡, Fixture=고정구 여유, Gouge=보통 미사용.
  - Deburr, Geodesic, Advanced Swarf, Multi-Axis Clearing/Finishing은 `combinedOffset` 사용.
  - 그룹은 상호 배타적: 면을 새 그룹에 넣으면 이전 그룹에서 빠진다.
  - 전환기에는 둘 다 공존. 새 코드는 `checkSurfaceSelectionSets`만 쓴다.
  - apply 전 `group.hasWarning` 확인(모서리를 넣는 등 잘못된 형상). 허용 안 되는 모드·전략 조합은 예외 → try/except.
- 지원 전략: Parallel, Scallop, Pocket, Adaptive(3D), Steep and Shallow, Flow, Geodesic, Deburr, 다축 Clearing/Finishing. Flow는 기본이 Model-Avoid, Drive-Machine.

---

#### 6. MFGDM API와 Fusion 데스크톱 API (MFGDMAPI_UM)

- MFGDM = Autodesk 클라우드 설계 데이터 GraphQL API. PartNumber, PartDescription 등 일부 속성이 클라우드로 옮겨졌다.
- `DataComponent`: `design.rootDataComponent`, 각 `occ.dataComponent`(None일 수 있음).
  - `mfgdmModelId`: 시간에 무관한 고유 ID(버전이 바뀌어도 불변).
  - `timestamp`: 데이터를 가져온 시점. 최신(at-tip)이면 빈 문자열일 수 있다.
- 이 값은 문서가 **저장되고 클라우드에 등록된 뒤**에만 있다. `documentOpened`로는 보장되지 않는다. **`MFGDMDataReady` 이벤트**를 구독해 그 뒤에 읽는다. 새 로컬 컴포넌트를 넣고 저장하거나 하위 조립품을 삽입한 뒤에도 이벤트가 다시 와야 그 컴포넌트 ID를 쓸 수 있다.
- `modelId` = 정체성(불변), `componentId` = modelId + 특정 시점의 상태(버전마다 다름).
- 레거시 PartNumber/PartDescription 데스크톱 API:
  - 이제 클라우드 속성이라 저장된 문서가 필요하다. 레거시 API는 개별 GraphQL 호출을 해 느리다. GraphQL로 묶어 가져오면 빠르다.
  - 루트 문서 미저장: 루트·새 내부 컴포넌트·새 외부 컴포넌트 모두 캐시 경로로 설정 가능, 저장 후 반영.
  - 루트 문서 저장됨: 루트는 GraphQL 경로로 동작. **저장 전 새 내부 컴포넌트에 PN/PD 설정은 실패**(유효한 modelId 없음). 새 외부 컴포넌트는 캐시 경로로 동작.
- 데스크톱 API에서 쓸 수 없는 GraphQL 작업(사용자 정의 속성 구조·값 변경): `createPropertyDefinitionCollection`, `updatePropertyDefinitionCollection`, `createPropertyDefinition`, `linkPropertyDefinitionCollection`, `setProperties`, `archivePropertyDefinition`, `unlinkPropertyDefinitionCollection`. 이유: 속성 컬렉션을 소유한 앱의 토큰과 관리자 권한이 필요하기 때문.
- 샘플: 부품 번호 설정, 부품 번호 읽기, 모든 속성 읽기.

---

#### NestKit 관련

검토한 코드: `nestfusion/camsetup.py`(전체), `nestfusion/bridge.py`(CAM 부분 560–779, 포켓·스케치 830–949), 저장소 전체에서 operations/strategy/Recognition/tool library 검색.
현재 NestKit은 **셋업만 만들고 작업(Operation)·공구·툴패스·포스트는 만들지 않는다**(검색 결과 `operations`, `compatibleStrategies`, `CAMManager`, `generateToolpath` 사용 없음).

### 이미 맞는 것
- **Choice 파라미터 설정 방식** — `camsetup.py:58-66 set_choice`: 먼저 `cv.value = '내부값'`, 거부되면 `param.expression = "'값'"`. 매뉴얼의 규칙(value는 따옴표 없는 내부 이름, expression은 작은따옴표 문자열)과 정확히 같다. `unquote`(36-39)도 맞다.
- **CAM 제품 없음 처리** — `camsetup.py:13-22 find_product`가 RuntimeError를 None으로 바꾼다. 매뉴얼 예제는 `None` 반환을 가정하지만 실제로는 예외라는 프로젝트 관찰을 반영해 두 경우 모두 안전. `bridge.py:642-657 _cam`은 매뉴얼 예제처럼 `CAMEnvironment` 작업공간을 열어 CAM 제품을 만들고 원래 작업공간으로 돌아간다 — 매뉴얼의 "제품은 작업공간을 연 뒤에만 생긴다"와 일치.
- **셋업 생성 흐름** — `bridge.py:749-760`: `createInput(OperationTypes)` → `models`/`stockMode`/파라미터 → `setups.add`. 매뉴얼 패턴과 같다. 파라미터 이름 `wcs_origin_mode`, `wcs_origin_boxPoint`(757, 690)는 매뉴얼 예제의 이름과 일치.
- **Model override 미사용** — `overrideModel`/`model`/`includeSetupModel`을 쓰지 않으므로 deprecation 영향 없음.
- 파라미터를 이름으로 찾을 때 None 검사(`_choice`, `bridge.py:665`) — 버전별로 파라미터가 없을 때 안전.

### 불일치·위험 (코드에서 확인함)
1. **"내부 값 공개 문서 없음" 전제가 일부 틀림** — `camsetup.py:3-5` 주석과 그에 따른 시행착오 구조(`bridge.py:689-733`). 매뉴얼(CAMIntroduction)은 `wcs_origin_mode='modelPoint'`, `wcs_origin_boxPoint='top center'`를 예로 들고, Shift-호버와 CAM_API_Utilities "Export Parameters"로 내부 이름 목록을 얻는 법을 알려 준다. 시행착오 자체는 안전망으로 유지해도 되지만, Export Parameters로 확인한 값(`'stockPoint'`, `'top 1'` 등 — `camsetup.py:37, 47` 주석에 이미 로그로 본 값)을 1순위 후보로 고정하면 매번 여러 값을 대입하며 WCS를 다시 계산하는 비용과 "엉뚱한 값이 우연히 맞음" 위험이 줄어든다.
2. **셋업 모델 바디 출처** — `bridge.py:752-755`는 Design의 바디(`b` 또는 `b.createForAssemblyContext(occ)`)를 `models`/`stockSolids`에 넣는다. 매뉴얼 예제는 `cam.designRootOccurrence.bRepBodies`(CAMIntroduction)나 `cam.manufacturingModels.item(0).occurrence...`(Machine/Avoid 예제)처럼 **CAM 제품 쪽 occurrence에서 얻은 바디**를 쓴다. 현재 방식이 실제로 동작한다는 기록이 있다면 문제는 아니지만, Manufacturing Model을 쓰는 문서나 향후 버전에서 어긋날 수 있다. 실패 시 대안 경로로 `cam.designRootOccurrence` 기준 프록시를 고려할 만하다. (매뉴얼은 "반드시"라고 쓰지 않으므로 확정 불일치는 아님.)
3. **WCS 단위 가정** — `camsetup.py:114-124 wcs_matches`는 `workCoordinateSystem`이 mm로 온다고 보고 cm·mm 둘 다 비교한다. 매뉴얼은 CAM 파라미터 값의 길이 단위를 cm로 못박지만 `workCoordinateSystem`의 단위는 다루지 않는다. 두 단위를 다 허용하면 원판이 원점 근처(오프셋 0)일 때 cm/mm 혼동이 숨겨질 수 있다(예: 목표 (0,0,0)은 양쪽 다 통과). 원점이 0인 첫 원판에선 무해하지만, 단위를 한 번 확정해 하나만 비교하는 편이 명확하다.
4. **되돌리기 시 셋업을 이름으로 찾음** — `bridge.py:622-633`은 기록된 이름과 같은 **모든** 셋업을 지운다. 셋업 이름은 `NestKit {원판이름}`(750)이라 여러 번 적용하면 같은 이름이 생길 수 있고(Fusion이 중복 이름을 자동으로 바꾸는지는 이 문서들로 확인 불가), 그러면 이전 적용의 셋업까지 지워질 수 있다. 사용자가 이름을 바꾸면 못 지운다. `Setups.itemByName`(매뉴얼)이 있지만 같은 한계가 있으니, 고유 접미사(apply_id)를 이름에 넣는 것이 간단한 대책.
5. **Jet 셋업의 파라미터 이름 가정** — `bridge.py:740`에서 `JetOperation`도 같은 `wcs_origin_*` 이름을 쓴다고 가정. None 처리는 되어 있으나(`_choice`), Jet 셋업에서 Export Parameters로 이름을 한 번 확인해 두는 것이 좋다.

### 도입할 만한 API
- **절단 작업 자동 생성**: `setup.operations.compatibleStrategies`로 사용 가능한 전략(예: 2D contour, jet용 전략)을 실행 중에 확인 → `operations.createInput(strategy)` → `operations.add`.
  - 윤곽 선택은 체인보다 **`FaceContourSelection`**(항상 닫힘, 안/밖 명확, `sideType`, `loopType=AllLoops`로 구멍 포함)이 파트 바디 바닥면에 적합. 체인을 쓰면 곡선을 연결 순서로 넣어야 하고, 첫 곡선의 매개변수 방향 기준 오른쪽이 절삭 쪽이며 `isReverted`로 뒤집는다.
  - 공통선 절단 경로 스케치(`bridge.py:835-853`, "CAM 트레이스" 용)는 지금 사용자가 수동 지정. 자동화하려면 체인 선택에 스케치 곡선을 순서대로 넣어야 한다(자동 연결 없음).
  - 파라미터 값은 cm 단위 `value`로, 사용자 식이 필요하면 `expression`(문서 단위)으로.
- **공구**: `CAMManager.get().libraryManager.toolLibraries.createQuery(...)` + `criteria.add('tool_diameter', ValueInput.createByReal(cm))`로 라우터 엔드밀을 찾거나 `adsk.cam.Tool.createFromJson`으로 만든다. 공구는 복사본이며 작업에 지정하면 문서 라이브러리로 복사된다. NestKit 배치 엔진 설정에도 같은 이름 `tool_diameter`가 있다(`bridge.py:224, 321`은 검증용 0). 엔진 쪽은 mm 기반 좌표를 쓰므로, CAM 공구 파라미터(cm)로 넘길 때 단위 변환에 주의.
- **포켓·구멍 인식**: NestKit은 파트에 수직 벽 포켓을 깎고(`bridge.py:877-905`), 내부 구멍(관통)을 만든다. `PocketRecognitionSelection`(최소·최대 깊이·코너 반경, `areHolesIncluded`)을 2D Pocket의 `pockets` 파라미터에 넣으면 포켓 가공을 자동 지정할 수 있다. 작은 원형 구멍은 `RecognizedHoleGroup.recognizeHoleGroups(bodies)`로 지름별로 묶어 드릴 작업에 쓸 수 있다(Design에서도 동작). `RecognizedPockets`는 비연관·안전성 미검사라 직접 쓰기엔 주의.
- **툴패스·포스트**: `cam.generateToolpath(setup)`은 비동기 — `GenerateToolpathFuture`로 완료 확인 후 `cam.postProcess(setup, PostProcessInput.create(...))`. `hasToolpath` 확인.
- 3D 작업을 추가할 일이 생기면 `model` 대신 `checkSurfaceSelectionSets` + `applyMachineAvoidGroups` 사용.
- MFGDM/PartNumber는 현재 코드에서 쓰지 않음(검색 결과 없음). 새 내부 컴포넌트("Nest Result", `bridge.py:397, 419`)에 부품 번호를 넣으려 하면, 저장된 문서에서 저장 전에는 실패한다는 점에 주의.


---

### Fusion API 사용자 매뉴얼 요약 — F (구성 규칙 · 판금 · 전자 · 볼류메트릭)

대상 파일 15개를 전부 끝까지 읽고 정리했다. 단위 표기: Fusion 내부 길이 단위는 cm.

---

#### 1. Configuration Rules (ConfigurationRules_UM.txt)

**제목**: Configuration Rules NIDL API Reference (프리뷰 API — 나중에 바뀔 수 있음)

**개념**
- 구성 규칙은 Configured Design의 "구성 항목(aspect)" 값을 제한하거나 정한다.
  - driven value: 값이 하나로 정해짐 → 사용자가 못 바꿈.
  - limited value: 허용 값의 부분집합 → 그 안에서만 바꿀 수 있음.
- 규칙은 모든 구성(표의 왼쪽→오른쪽 행)마다 평가된다. 규칙끼리는 위→아래 순서로 평가된다.
- UI의 Rules Canvas와 같은 규칙. API로 만든 규칙은 캔버스에 보이고, 반대도 된다.
- 규칙은 구성 표의 **top table** 열에만 작용한다 (theme 표에 직접은 아님. 단 top table의 theme 열 값은 theme 표의 행 키).

**객체 모델**
- 입구: `Design.configurationRulesManager` → `ConfigurationRulesManager`. Configured Design이 아니면 `None`.
- 규칙은 디자인에 저장된다. 읽을 때마다 별도 요청이다 → 필요한 것을 변수에 담아 두고 반복 호출을 피한다.
- `ConfigurationRule`: `id`, `name`, `comment`, `isActive`, `body`. UI의 "Rule 블록" 자체가 이 객체다 (body 안의 블록이 아님).
- 읽기/수정 결과에는 `issues` 배열이 붙는다. 비어 있으면 깔끔하게 적용됨. 치명적 문제는 예외(RuntimeError, C++은 `getLastError`).
- issues(내 호출의 문제)와 statuses(규칙 엔진이 마지막 실행에서 찾은 문제)는 다르다. 둘 다 봐야 한다.

**전제 조건**
- 활성 문서가 Configured Design이어야 한다.
- 읽기는 모든 Fusion에서 가능. 생성/수정/삭제는 **Fusion Design Extension** 필요(없으면 예외).
- status 조회 3종은 메모리 데이터만 읽어 싸다. 규칙 실행을 유발하지 않는다.
- 모든 작업은 활성 디자인 대상. 호출이 반환되면 즉시 규칙이 적용된다(별도 apply 없음).

**읽기**
- `getRules()` → `ConfigurationRulesResult` (평가 순서). `rules` 컬렉션을 돈다.
- `itemById(id)` → `ConfigurationRuleResult`. id가 비었거나 없으면 예외.
- `itemByIds(ids)` → 없는 id는 `RULE_NOT_FOUND` issue로 빠짐. 전부 없으면 `NO_MATCHING_RULES` 오류. 빈 배열이면 전부 반환.
- 읽기에서도 issues 확인(예: `CONVERSION_WARNING`).

**수정 — `modifyRules(ConfigurationRulesModifyInput.create())`**
- 입력 컬렉션 3개(모두 선택): `rules`(추가/수정), `deleteRuleIds`, `orderedRuleIds`.
- 적용 순서 고정: 삭제 → 재정렬 → 추가/수정.
- 전부-아니면-전무가 **아니다**. 블록 하나가 검증 실패하면 빈 placeholder로 바뀌고 `VALIDATION_FAILED` issue만 남는다. 나머지는 적용됨.
- 결과의 `rules`는 추가/수정된 규칙의 사후 상태(입력 순서). 새 규칙 id를 여기서 얻는다.
- 추가: id가 빈 규칙 = 새 규칙. `ConfigurationRule.create()`.
- 수정: id가 있는 규칙 제출. `name`/`comment`/`isActive`는 필드별 병합. `body`는 **통째로 교체**.
- 삭제: 없는 id는 `RULE_NOT_FOUND`, 나머지는 삭제됨.
- 재정렬: `orderedRuleIds`가 비어 있지 않으면 삭제 후 남은 모든 규칙을 정확히 한 번씩 나열해야 한다. 비면 순서 유지.
- 편의 메서드: `addRule(name)`(빈 body 규칙, `ConfigurationRuleResult` 반환), `deleteRule(id)`(True/False).
- 복제: `toJson()` → `ConfigurationRule.fromJson()` → `clearId()`. `clearId`는 규칙 id만 지운다. 블록마다 원래 `blockId`가 남아 있어 블록마다 `BLOCK_ID_CONFLICT` issue가 생긴다(복사는 정상 생성됨). 깔끔하게 하려면 중첩 블록(condition, thenBlocks, elseIfBranches, elseBlocks)까지 `blockId = ''`.
- 같은 이름은 자동으로 "이름 2"처럼 바뀐다.
- JSON 왕복 시 이 버전이 모르는 블록은 읽기 전용 `ConfigurationRuleRawStatement` / `RawCondition`으로 보존된다.

**규칙 body 블록**
- 문장(statement) 블록 — body, If의 then/else에만: `ConfigurationRuleSetBlock`(열에 값 지정), `ConfigurationRuleIfBlock`, `ConfigurationRuleCommentBlock`(동작 없음).
- 조건(condition) 블록 — 조건 슬롯에만: `ConfigurationRuleGetBlock`(열 읽고 비교), `AndBlock`/`OrBlock`(left/right), `NotBlock`(operand).
- 모든 블록은 클래스의 정적 `create()`로 만든다.
- If 블록: `condition`, `thenBlocks`, `elseIfBranches`(`ConfigurationRuleIfBranch` 목록), `elseBlocks`. 첫 참 분기만 실행, 없으면 else.
- 읽을 때 블록은 추상 기본형으로 온다 → 구체 클래스의 `cast()`로 분기(아니면 None).
- 연산자/값/columnId 중 하나라도 없는 Get/Set 블록 = placeholder(저장은 되나 무동작). 해석 불가 columnId나 잘못된 연산자/값도 제출 시 placeholder + `VALIDATION_FAILED`.

**Block ID**
- 새로 만든 블록은 `blockId`가 빔. 제출 시 Fusion이 발급, 다음 읽기에서 보인다.
- 직접 지정 가능. 충돌하면 새 id 발급 + `BLOCK_ID_CONFLICT`. 항상 다시 읽어서 확인.
- body 교체 시 읽어 온 블록 객체를 그대로 수정하면 id가 보존된다 → status가 블록을 가리킬 수 있다.

**열(Column)과 값**
- columnId는 절대 지어내지 말고 `Design.configurationTopTable.columns`에서 얻는다. 타입은 `isinstance`로: `ConfigurationParameterColumn`, `ConfigurationSuppressColumn`, `ConfigurationVisibilityColumn`, `ConfigurationInsertColumn`, `ConfigurationThemeColumn`.
- 드롭다운(theme/insert) 값 = `ConfigurationRow.id`(옵션 키). 표시 이름이 아님. `top.customThemeTables`의 행에서 얻는다.
- 구성 이름은 고정 id `"CONFIGURATION_NAME"`, 읽기 전용(Get만).
- 값 클래스: number → `ConfigurationRuleExpressionValue`(가능하면) / `NumberValue` / `GetRangeValue`·`SetRangeValue` / `NumberSelectionValue`; text → `ExpressionValue` / `StringValue`; boolean → `BooleanValue`; dropdown → `StringListValue`(단일 `StringValue`도 쓰기는 되지만 리스트로 읽힘).
- 지원 열: 숫자·텍스트 파라미터(텍스트 Set은 Equals만), 억제, 가시성, theme, insert, 조인트 aspect(읽기/쓰기). 미지원: Property 열, Boolean 파라미터 열, thread/hole aspect → `COLUMN_NOT_SUPPORTED`.
- 연산자: number Get = Equals, NotEquals, GreaterThan(OrEqual), LessThan(OrEqual), Range, AnyOf, NoneOf / Set = Equals, Minimum, Maximum, Range, AnyOf. text Get = Equals, NotEquals, Contains, NotContains / Set = Equals. boolean·dropdown = Equals, NotEquals. 이름 뒤에 `...ConfigurationRuleGetOperator` 접미사.
- 숫자 값은 내부 단위(cm, rad). 400 mm = 40.0, 90° = 1.5708.
- Boolean: 억제 열에서 True = 피처 존재(억제 안 됨). 가시성 True = 보임.

**표현식**
- `ConfigurationRuleExpressionValue.create('400 mm')`. Parameter.expression과 같은 문법. 단위를 스스로 가짐 → 표현식 사용 권장(고정값도).
- 단위 없는 숫자는 열 파라미터의 단위를 따른다. 텍스트 리터럴은 작은따옴표, `if(cond; a; b)` 가능.
- 표현식을 받는 연산자: Get의 Equals/NotEquals/대소비교 6종, Set의 Equals. Get Range는 `minExpression`/`maxExpression`로만.
- 제출 시 검증. 사전 검사 API 없음(`UnitsManager.isValidExpression`은 문법·단위만). 실패 사유 예: `emptyExpression`, `parseError`, `variableNotFound`, `unitMismatch`, `sameVariableUsed`(자기 열 참조). 사유 문자열로 분기하지 말 것.
- 구성별로 평가하다 실패(0으로 나눔 등)하면 issue가 아니라 status `ERR_EXPRESSION_INVALID`.
- 다시 읽으면 정규화된 형태(공백·숫자·단위가 다를 수 있음). 리터럴 값도 표현식으로 읽힐 수 있다 → 둘 다 cast로 확인.

**Range / AnyOf / NoneOf**
- Get Range: `ConfigurationRuleGetRangeValue.create(hasMin, min, hasMax, max)` 후 `minExpression`/`maxExpression` 지정. 표현식 지정 시 hasMin=True, min은 0.0으로 읽힘. `min` 지정 시 표현식 지워짐. `hasMin=False`면 아래쪽 개방. 빈 문자열 표현식은 "표현식 없음"(min/hasMin 그대로 — 0.0 하한이 남음 주의).
- Set Range: `ConfigurationRuleSetRangeValue.create(hasMin,min,hasMax,max,hasIncrement,increment)`. 최소 하나 지정, min ≤ max. Minimum/Maximum보다 Range 권장. Get용/Set용 range 클래스를 섞지 말 것.
- AnyOf/NoneOf: `ConfigurationRuleNumberSelectionValue.create()` + `entries = [ConfigurationRuleNumberSelectionEntry.create(값, isSelected)]`. 최소 하나 선택. Set 쪽 NoneOf 없음.

**Issue 코드**: `VALIDATION_FAILED`, `COLUMN_NOT_SUPPORTED`, `RULE_NOT_FOUND`, `DELETE_FAILED`, `CREATE_FAILED`, `CONVERSION_WARNING`, `EXTENSION_REQUIRED`, `BLOCK_ID_CONFLICT`, `BLOCK_ID_NOT_PRESERVED`. 모르는 코드는 불투명 문자열로 취급. `ConfigurationRulesIssue`: code, message(비현지화), ruleId, columnId, path, ruleIndex(`hasRuleIndex`로 확인 — path 파싱 대신 사용).

**Rule Status**
- 규칙 1개 × 구성 1개당 하나. 문제만 보고된다(없으면 정상). 규칙이 한 번도 안 돌았으면 빈 결과(오류 아님).
- `getStatuses()`(항상 결과), `getStatusesByRuleId(id)`(없는 규칙이면 None — **비활성 규칙도 None**), `getStatusesByConfigurationId(id)`(top table 행이 아니면 None). 빈 id는 예외.
- None과 빈 결과는 반대 의미. None 먼저 확인할 것. 비활성/삭제 구분은 `itemById`.
- 결과: `statuses`(순서 보장 없음), `errorCount`/`warningCount`/`infoCount`(합 = 길이). 시점 스냅샷 — 갱신 안 됨.
- Status 필드: severity, code, message(현지화), ruleId, configurationId(빈 값 가능), blockId(빈 값 가능).
- 심각도: Information(적용됨), Warning(적용됐지만 예측 불가 가능), **Error(그 구성에선 규칙이 꺼짐)**.
- 코드: `ERR_CONSTRAIN`, `ERR_EXPRESSION_INVALID`, `ERR_INVALID_INPUT`, `ERR_UNHANDLED`, `WARN_CUSTOM_CONSTRAIN`, `WARN_SNAP_CONSTRAIN`, `WARN_INCOMPLETE`, `INFO_CONSTRAIN`, `INFO_SNAP_CONSTRAIN`, `INFO_CYCLE`.
- 구성별 조회 결과에는 configurationId가 빈 status도 섞여 온다.
- blockId로 블록 찾기: If 블록의 condition/then/elseIf/else, And/Or/Not의 operand까지 깊이 우선 탐색.

**모범 사례**
- 규칙 하나에 관심사 하나. 명확한 이름. comment와 CommentBlock 활용. 표현식 우선. 블록 다 채우기.
- 평평하게: 중첩 If 대신 elseIfBranches, 중첩 And/Or 대신 Range나 다중 값 리스트.
- 같은 열을 여러 Set이 같은 조건으로 제한하면 **교집합**(좁힐 수만 있음). 공통 값이 없으면 오류.
- 순환 금지: 규칙 A가 Width←Length, B가 Length←Width. 표현식 안의 파라미터 참조도 읽기다. Fusion은 자기 열 참조만 거부하고, `INFO_CYCLE`은 Get/Set 열만 비교하므로 표현식 순환은 못 잡는다.

---

#### 2. Introduction to the Sheet Metal API (SheetMetalIntroduction_UM.txt)

- 디자인 작업공간의 판금 규칙·피처·플랫 패턴을 그대로 API로 다룬다. Python/TypeScript/C++ 동일.
- **파라메트릭(히스토리) 디자인 필수.** 다이렉트(히스토리 없음) 디자인에서는 판금 미지원.
- 진입점 두 개:
  - 규칙 → Design: `design.designSheetMetalRules`, `design.librarySheetMetalRules` (`SheetMetalRule`).
  - 피처·플랫 패턴 → Component: `component.features.flangeFeatures`, `.hemFeatures`, `.ripFeatures` …, `component.flatPattern`.
- 예외: 플랫 패턴 위 스케치는 문서 `products` 컬렉션의 해당 `FlatPatternProduct`를 거친다.
- 하위 주제: Overview, Rules and Conversion, Features, Flat Patterns.

#### 3. Sheet Metal API Overview (SheetMetalOverview_UM.txt)

- 판금 피처도 `Component.features`에 다른 피처와 같이 있다. 컬렉션:
  - `flangeFeatures`(베이스·컨투어·에지 플랜지), `loftedFlangeFeatures`, `hemFeatures`, `ripFeatures`, `cornerClosureFeatures`, `joinByBendFeatures`, `unfoldFeatures`(임시 펼침), `refoldFeatures`, `foldFeatures`(명시적 굽힘선), `sheetMetalFilletFeatures`, `sheetMetalChamferFeatures`.
- **판금 바디 = 판금 규칙이 적용된 바디. `BRepBody.isSheetMetal`로 판별.**
- 규칙: `designSheetMetalRules`(문서 저장), `librarySheetMetalRules`(라이브러리).
- **판금 컴포넌트당 플랫 패턴은 하나.** `Component.flatPattern`, 없으면 `None`.
- 플랫 패턴마다 `FlatPatternProduct`가 따로 있다. 스케치할 때만 필요.
- 피처 공통 패턴: 컬렉션 → `createInput`/`create…Input` → 속성 설정 → `add(input)`.
- 여러 에지/프로파일을 받는 입력은 **ObjectCollection이 아니라 Python list**.

#### 4. Sheet Metal Rules and Conversion (SheetMetalRules_UM.txt)

- `SheetMetalRule`: 재료별 제조 파라미터 묶음 — 두께, 굽힘 반경, k-factor, 릴리프 등. 바디별이 아니라 **컴포넌트에** 할당(재질 할당과 비슷).
- 규칙을 새로 만들 수 없다. `SheetMetalRules.addByCopy(기존규칙, '새 이름')`으로 복사 후 수정.
- `designSheetMetalRules`는 디자인에 판금이 생긴 뒤에만 사용 가능. 새 디자인이면: 라이브러리 규칙을 `component.activeSheetMetalRule`에 지정 → 첫 판금 피처 생성 → 그 뒤 디자인으로 복사.
- 예: `design.librarySheetMetalRules.itemByName('Steel (mm)')`.
- `thickness`, `bendRadius`는 `SheetMetalRuleValue` → `.value`(cm) 또는 `.expression`(예: `'2 mm'`, `'Thickness'`). `thickness.value = 0.2`는 2 mm.
- `kFactor`는 단위 없는 실수, 규칙에 직접(`SheetMetalRuleValue` 아님).
- 그 밖에 릴리프 모양/크기, 마이터·립·심 간격 등은 레퍼런스 참조.
- `addByCopy`를 design 쪽에 호출하면 문서 저장, library 쪽이면 라이브러리 저장.
- 할당: 판금 피처 만들기 전에 `component.activeSheetMetalRule = …` (중첩 컴포넌트도 동일).
- **변환**: 가져온 솔리드나 일반 돌출 바디는 판금이 아니다 → 판금 피처 사용 불가. `BRepBody.convertToSheetMetal(두께측정면, 규칙)`. 큰 평면 하나를 넘기면 그 면에서 두께를 잰다. 변환 후 `isSheetMetal == True`.

#### 5. Sheet Metal Features (SheetMetalFeatures_UM.txt)

- 입력 객체 = 명령 대화상자. 에지 플랜지 대화상자 ↔ `EdgeFlangeInput` 대응: 에지(edgeDefinitions), 높이/`setToObjectExtent`, `angle`, `heightDatumType`, `bendPositionType`, `bendRadiusOverride`/`bendReliefOverride`, `twoBendCornerOverride`/`threeBendCornerOverride`.
- **플랜지** (`flangeFeatures`): `EdgeFlangeInput`, `BaseFlangeInput`(프로파일에서 새 판금 바디), `ContourFlangeInput`(열린 프로파일을 거리만큼).
- **에지 플랜지**: `createEdgeFlangeInput(edges, 높이)`. 높이는 모든 에지 공통. 직접 넘긴 에지는 전체 길이로 고정. 폭을 바꾸려면 빈 리스트로 만들고 `edgeDefinitions.addFullLengthEdge` / `addSymmetricEdge`(값의 2배가 총폭) / `addTwoSidedEdge` / `addTwoOffsetsEdge`. `heightDatumType`: Outer(기본)/Inner/TangentToBend. `isMiteredCorners`, `setToObjectExtent(entity, offset)`.
- **베이스/컨투어**: 먼저 `activeSheetMetalRule` 지정(두께 결정). 중첩 컴포넌트면 `Occurrence.activate()` 먼저 — 안 하면 루트에 생김. `operation`은 NewBody(기본)/NewComponent만. `orientation`: SideOne/SideTwo/Centered. 컨투어는 `Component.createOpenProfile(curve, True)`로 열린 프로파일. `setSymmetricDirection('10 mm')` → 양쪽 각 10 mm(총 20 mm).
- **로프트 플랜지** (`loftedFlangeFeatures`): 서로 다른 평면의 프로파일 정확히 2개, 둘 다 열림 또는 둘 다 닫힘. `formingType`: BrakeForm(기본, 평면 패싯+직선 굽힘) / DieForm(매끈한 면). 브레이크 성형이면 add 전에 패싯 제어 필수 — `setFacetControlByChordTolerance` / `ByFacetAngle` / `ByFacetDistance` / `ByFacetNumber`(1~1000).
- **헴** (`hemFeatures`): `createHemFeatureInput()` 후 스타일별 setter(`setFlatHem`, `setRolledHem` 등 — flat/open/rolled/rope/teardrop/double). 굽힘 위치는 `StartEdgeBendPositionType` 또는 `TangentToSideBendPositionType`만(Inside 등은 거부). 세 번째 인자 isFlipped.
- **립** (`ripFeatures`): 닫힌 형상을 펼 수 있게 틈을 낸다. `setByFace`(면 제거), `setAlongEdge(edge, gap)`(같은 쪽 매끈하게 이어진 두 면 사이 에지만 — 날카로운 모서리·외곽 에지는 거부), `setBetweenPoints(p1, p2, gap, off1, off2)`.
- **코너 클로저** (`cornerClosureFeatures`): `createInput(dominantEdge, submissiveEdge)` — 두 플랜지의 직선 에지. 기본 정렬은 대칭 gap(`gap`). `setToOverlapAlignmentType(overlap 0~1, isFlipped)`. `isWidthExtentAligned`(기본 True), `bendTransition`: Smooth(기본)/StraightLine/TrimToBend. 읽기 전용 `closureType`(2굽힘/3굽힘). **개인용 Fusion에서 overlap은 예외.**
- **Join by Bend** (`joinByBendFeatures`): 두 판금 바디의 에지 하나씩. 굽힘 반경/릴리프 override만. **개인용 Fusion에서 예외.**
- **규칙 override**: `BendRadiusOverride`, `BendReliefOverride`, `TwoBendCornerOverride`, `ThreeBendCornerOverride`. 지원 표 — 베이스 플랜지: 없음 / 컨투어: 반경 / 에지: 반경·릴리프·코너 / 헴: 반경(rolled·rope·teardrop 제외), 릴리프(open·double만) / 코너 클로저: 코너(closureType에 맞게) / Join by bend: 반경·릴리프. 입력에서 `…Override.setOverride(...)`. 기존 피처는 `timelineObject.rollTo(True)` → 수정 → `design.timeline.moveToEnd()`. 모든 override에 `isOverridden`, `clearOverride()`.
- **펼침/다시 접기**: `UnfoldFeature`는 정지면 기준 **임시** 펼침(그 위에 스케치·구멍 추가용). `RefoldFeatureInput`은 그 unfold 피처로 만든다. unfold 입력은 `isUnfoldAllBends = True` 또는 `bendFaces`(굽힘의 안/바깥 원통면) 중 하나 필수 — 둘 다 없으면 add 실패. `FoldFeatures`는 별개(명시적 굽힘선).
- **판금 필렛/챔퍼**: 일반 필렛/챔퍼와 별도. 두께 방향 에지(앞/뒷면에 수직)만. 에지 세트별 반경/거리(`edgeSetInputs.add(edges, value)`). **개인용 Fusion에서 예외.**

#### 6. Flat Patterns (SheetMetalFlatPatterns_UM.txt) — NestKit에 가장 중요

- 플랫 패턴 = 판금 컴포넌트의 **영구적인** 펼친 짝. 임시 Unfold 피처와 다르다.
- `FlatPattern`은 펼친 형상을 노출: 굽힘선, 범위선(extent lines), 펼친 바디의 윗면·아랫면·옆면.
- **생성**: 판금 바디를 가진 컴포넌트에서 `component.createFlatPattern(stationaryFace)`. 정지면을 기준으로 나머지가 펼쳐진다. `FlatPattern`을 바로 반환.
  - **이미 플랫 패턴이 있으면 실패.** 기존 것은 `component.flatPattern`(없으면 None)으로 얻는다.
  - `FlatPattern`은 **타임라인 피처**다(=디자인을 수정함).
- 주요 멤버:
  - `flatBody` — 펼친 BRepBody
  - `bendLinesBody` — 굽힘선 형상
  - `extentLinesBody` — 범위선
  - `topFace`, `bottomFace`, `sideFaces` — 펼친 바디의 면
  - `foldedBody` — 원래 접힌 바디
  - `getBendInfo(bendEdge)` → `(ok, isBendUp, bendAngleRad)` 접는 방향·각도
- **플랫 패턴 위 스케치**: 각 플랫 패턴은 문서 안에 자기 `FlatPatternProduct`가 있다. 스케치는 그 제품의 `rootComponent`(`FlatPatternComponent`)에서. `FlatPattern`에서 제품으로 가는 속성이 **없다** → `doc.products`를 돌며 `FlatPatternProduct.cast(product).flatPattern.entityToken == flatPattern.entityToken`으로 찾는다. 그 뒤 `fpComponent.sketches.add(flatPattern.topFace)`. 스케치 좌표는 cm.
- **굽힘 정보 읽기**: `for e in flatPattern.bendLinesBody.edges: ok, up, ang = flatPattern.getBendInfo(e)`.
- 작업 순서: (1) 디자인에서 판금 바디 생성 → (2) `createFlatPattern` → (3) 굽힘 읽기·`FlatPatternComponent`에 스케치.
- 레퍼런스: FlatPattern, FlatPatternProduct, FlatPatternComponent. API Samples의 Sheet Metal 분류에 전체 샘플.

---

#### 7. Introduction to the Electronics API (ElectronicsIntro.txt)

- 네임스페이스 `adsk.electron`. 회로도·PCB·라이브러리 자동화용.
- **프리뷰, 디자인 수정은 읽기 전용**: 데이터 읽기, 객체 탐색, 좌표 변환, 내보내기만. 쓰기(레이아웃 생성/편집)는 공개 API에 없음.
- 객체 모델은 EAGLE ULP와 같은 개념. Python/C++로 쓰고 컨텍스트는 Fusion 방식으로 얻는다.
- `app.activeProduct`를 `Schematic` / `Board` / `Library` / `EcadDesign`으로 cast — 맞는 하나만 None이 아님(문서·작업공간에 따라).
- 컬렉션: `count` + `item(i)`(0 기반). 예: `schematic.sheets`, `libraries`, `variantDefs`.

#### 8. Electronics Data Model (ElectronicsDataModel.txt)

- 최상위 제품 4개: `EcadDesign`(회로도+보드 묶음 프로젝트), `Schematic`(시트, 연결), `Board`(요소 배치, 신호, 레이어, 보드 형상), `Library`(심볼, 패키지, 디바이스 세트, 디바이스).
- 연결: `EcadDesign.schematic`/`.board`; `Schematic.linkedBoard`, `.parentDesign`; `Board.linkedSchematic`, `.parentDesign`; `Library.parentDesign`(독립 라이브러리면 None).
- 계층 탐색은 모든 단계에서 `count`/`item(i)`. 예: Schematic → `sheets` → `Sheet.instances`(inst.x, inst.y). Library → `deviceSets` → `devices`.
- (주의: 페이지 예제의 `app.log("({inst.x}, {inst.y})")`는 f 접두사가 빠져 있어 그대로 쓰면 변수 값이 안 찍힌다.)

#### 9. Unit Conversion (ElectronicsUnits.txt)

- 좌표·크기는 부호 있는 정수 내부 단위(ULP와 동일). **1 count = 1/320000 mm** (0.003125 µm).
- 정적 변환 `adsk.electron.Units`: `u2mm`, `u2inch`, `u2mil`, `u2mic` — int 받아 float 반환.
- 예: `board.elements.item(i)`의 `x`, `y`, `name` → mm. `sheet.area`의 `x1,y1,x2,y2` → mm.

#### 10. Exporting Electronics Documents (ElectronicsExport.txt)

- `ElectronicsExportManager` — 직접 만들지 않고 `Board.exportManager` / `Schematic.exportManager` / `Library.exportManager`로 얻는다.
- 흐름: `create…ExportOptions(outputPath)` → (선택) `options.outputPath` 변경 → `execute(options)` → **bool 반환 확인**.
- 형식(EAGLE 9.6.2): Board `createEagleBrdExportOptions` → .brd, Schematic `createEagleSchExportOptions` → .sch, Library `createEagleLbrExportOptions` → .lbr.
- 엉뚱한 제품의 매니저에서 팩토리를 부르면 None.
- `outputPath`는 파일명·확장자 포함 전체 경로.

---

#### 11. Introduction to the Volumetric Modeling API (VolumetricModeling_UM.txt)

- 네임스페이스 `adsk.volume`. 암시적(implicit) 형상을 코드로 정의/편집. 두 그래프의 출력 채널을 합쳐 하나의 SDF를 만들고, 필요하면 메시로 변환.
- **API 전용 워크플로**: 그래프 편집(노드 연결 등)은 UI가 없다. UI의 볼류메트릭 피처와는 별개 흐름.
- 고급 기능 — 커스텀 명령/커스텀 피처 경험 필요.
- 객체: `VolumetricModel`(Component 소속, 그래프 2개) → `Graph` → `GraphNode` + `GraphConnector`. 노드 파라미터는 `GraphNodeProperty`(예: `ScalarGraphNodeProperty`, `GeometryGraphNodeProperty`, `TransformReferenceGraphNodeProperty`).
- `VolumetricModel.createSampler()` → `VolumetricSampler` → `VolumetricScalarSample`/`VectorSample`/`ColorSample`.
- 피처 수준: `VolumetricCustomFeatures`(피처 생성 + 모델 얻기), `GraphNodes`, `VolumetricModelToMeshFeatures`(메시 바디로).
- 사용 전 확인: `hasattr(adsk, 'volume')`, `hasattr(adsk.volume, 'VolumetricModel')`.
- 샘플: Volumetric Custom Feature Sample(자이로이드 격자).

#### 12. Volumetric Graphs and Channels (VolumetricGraphsAndChannels_UM.txt)

- 모델 = `PrimaryGraph`(반복 안 되는 전역 요소: 경계 SDF, 격자·텍스처 좌표 변환, 밀도, 색) + `CellGraph`(단위 셀, 좌표 [0,1]³).
- 각 그래프는 **DAG**(순환 금지).
- 노드: 속성(properties), 입력 핀, 출력 핀. `GraphNodes.add(name, typeString)`, `GraphNodes.outputNode(GraphOutputNodeTypes.X)`, `GraphNodePin.connect`. 핀 인덱스 0 기반. 연결 확인 `Graph.connectors`, `GraphNodePin.connectors`.
- 출력 채널(입력 핀 1개, 출력 없음):
  - Primary: `BoundarySDF`(스칼라, 메소구조와 max로 결합), `Color`(레벨셋과 독립), `LatticeDensity`(격자 모양에서 뺌), `LatticeCoordinates`(벡터), `TextureDensity`(경계 근처만, 텍스처 모양에 곱함), `TextureCoordinates`(벡터).
  - Cell: `CellLatticeShape`, `CellTextureShape`(스칼라 SDF).
- 핀 데이터 타입: Scalar(1), Vector(3), Color(4: r,g,b,a).
- 최소 예: `features.volumetricCustomFeatures.createInput(body)` → `add` → `VolumetricModel.cast(feature.volumetricModel)`. BoundarySDF 채널은 자동 생성. `ConstantScalar` 노드의 `value` → LatticeDensity. `volumetricModelToMeshFeatures.createInput(model)` → `add`.
- 검증: `Graph.canEvaluateGraph`, `GraphNode.hasValidProperties`.
- 예제: 격자(ConstantScalar 밀도 + `TransformCoords`의 `scaling` + 자이로이드 `FunctionVectorToScalar`), `ControlPointMapScalarToScalar`(위치별 밀도, `ScalarControlPointMapGraphNodeProperty.addPoint`), 색 램프 `ControlPointMapScalarToColor`, 좌표 변환 `TransformCoords`/`TwistCoords`/`HomogenousTransformCoords`(`scaling`, `translation`), 텍스처, `ConstantColor`(`adsk.core.Color.create`).
- 결합식: `levelset = max(latticeMeso, boundarySDF + textureMeso)`.

#### 13. Volumetric Function Expression Syntax (VolumetricFunctionSyntax_UM.txt)

- 함수 노드: `FunctionScalarToScalar`, `FunctionVectorToScalar`, `FunctionVectorToVector`, `FunctionVectorToColor`. 식은 문자열 속성.
- 벡터 입력이 연결 안 돼 있으면 평가 지점(x,y,z)이 암묵적으로 들어간다(자이로이드가 배선 없이 동작하는 이유).
- 입력 변수: 스칼라 `x` / 벡터 `x,y,z` / 색 입력 노드는 없음.
- 출력 속성 이름: 스칼라 `function`, 벡터 `x`,`y`,`z`(식 3개), 색 `r`,`g`,`b`,`a`(식 4개).
- 이항: `+ - * / ^`, `mod(a,b)`, `max(…)`/`min(…)`(가변 인자), `pow`, `norm(a,b)`, `norm2(a,b)`, `clamp(v,min,max)`, `select(a,b,c,d)` = a<b ? c : d.
- 단항: `floor, ceil, round, sin, cos, tan, asin, acos, atan, abs, log, exp, sqrt`, `atan2(a,b)`.
- 상수: `pi`, `pi2`(2π), `e`.

#### 14. Volumetric Node and Property Reference (VolumetricNodeReference_UM.txt)

- 노드 나열: `for node in graph.nodes: node.nodeType, node.name, node.properties`. `GraphNodes.itemByName`, `asArray`. 가능한 타입 문자열은 `Graph.allPossibleNodeTypes`.
- 속성 클래스: `ScalarGraphNodeProperty`, `Vector3DGraphNodeProperty`, `ColorGraphNodeProperty`, `StringGraphNodeProperty`(함수식, 커스텀 SDF 콜백 id), `IntegerGraphNodeProperty`, `BooleanGraphNodeProperty`, `GeometryGraphNodeProperty`(BRep 참조, `beamNetwork`도), `TransformReferenceGraphNodeProperty`(Occurrence), `Matrix3DGraphNodeProperty`, `ScalarControlPointMapGraphNodeProperty`, `ColorControlPointMapGraphNodeProperty`.
- 노드 타입:
  - SDF: `BoxSDF`, `CylinderSDF`, `SphereSDF`, `TorusSDF`, `PlaneSDF`, `ReferencedGeometrySDF`, `Shell`.
  - 형상 참조: `ReferencedCurveLength`, `ReferencedCurveCoords`, `ReferencedFaceCoords`.
  - 상수/노이즈: `ConstantScalar`, `ConstantColor`, `PerlinNoiseScalar`, `VoronoiNoiseScalar`, `InvertDensity`, `GradientVector`.
  - 이미지: `ImageSamplerScalar/Vector/Color`, `3DImageSamplerScalar`, `ExternalColor`.
  - 좌표: `TransformCoords`, `HomogenousTransformCoords`, `TwistCoords`, `AxisBasedDeformCoords`, `SphereCoords`, `TorusCoords`, `CylinderCoords`.
  - 맵/감쇠: `ControlPointMapScalarToScalar`, `ControlPointMapScalarToColor`, `FalloffMapping`.
  - 변환/수학: `VectorToColor`, `CombineScalarsToVector/Color`, `SplitVectorToScalars`, `SplitColorToScalars`, `LengthOfVector`, `NormalizeVector`, `BinaryOperatorScalar/Vector/Color`, `MultiplyScalar/Vector/Color`.
  - 함수: 4종(위 참조).
- 좌표·셀 모양 노드는 보통 Cell 그래프, 경계·밀도 노드는 Primary 그래프.
- `ReferencedGeometrySDF`: `GeometryGraphNodeProperty.cast(node.properties.itemByName("geometry")).value = [body]`. 어셈블리면 `createForAssemblyContext`. `Shell` 노드의 `thickness`로 오프셋.

#### 15. Volumetric Advanced Topics (VolumetricAdvancedTopics_UM.txt)

- SDF: 바깥 양수, 안쪽 음수, 표면 0. 표면 = 0 레벨셋. 메시·샘플·렌더 모두 BRep이 아닌 평가된 필드 기반.
- 평가 파이프라인: 좌표 매핑(셀 [0,1]로 감싸기) → 셀 모양 평가 → 밀도 결합(격자 = 모양 − 밀도, 텍스처 = 모양 × 밀도) → 경계 결합(텍스처를 경계 SDF에 더하고, 그것과 격자의 max가 최종 레벨셋) → 색은 독립.
- 어셈블리: 모델은 부모 컴포넌트 좌표계. 하위 컴포넌트의 바디는 `body.createForAssemblyContext(occurrence)` 프록시로. 참조 노드는 `TransformReferenceGraphNodeProperty`에 occurrence 지정.
- 지원 여부: 같은 컴포넌트 경계 바디(지원), 직계 자식 occurrence 프록시(지원), `ReferencedGeometrySDF`+BRep(지원), BeamNetwork(지원), 깊은 중첩 경로(주의·검증 필요), **다른 문서 형상 참조(미정의·미지원)**.
- 커스텀 SDF 콜백(C++): `CustomSDFCallbackEventHandler` 상속 + `VolumetricModel.registerCustomSDFCallback` / `unregisterCustomSDFCallback`. Python에선 `GeometryGraphNodeProperty.customSDFCallbackID = "이름"`으로 참조만. 콜백은 재진입 가능하게, 블록·문서 수정·재귀 평가 금지. 반환은 **cm 단위** 부호 거리. 수백만 번 호출되므로 로그 최소화. 메시 전에 샘플러로 검증.
- 샘플링: `model.createSampler()` → `setSamplePoints` / `setBoundingBoxSampling` / `setPlaneSampling` → `evaluateDensity` / `evaluateLevelSet` / `evaluateColor` / 특정 노드 `evaluate`. `evaluateDensity`는 스케일 없음(255로 나누지 말 것). `samplePointCount`.
- 메시 변환: `VolumetricModelToMeshFeatureInput` — `isComputeSuspended`, `isSmallShellsRemoved`, `isVolumetricModelRemoved`, `smallShellThreshold`, `meshingApproach`(`VolumetricMeshingApproachTypes`: marching cubes / Advanced — 날카로운 경계 보존, 더 느림), `refinementType`(Low/Medium/High/Custom — 프리셋은 크기와 무관하게 비슷한 샘플 수).

---

#### NestKit 관련

### A. 현재 바디 읽기 코드는 굽힌 판금 바디를 잘못 읽는다 (확인한 코드 기준)

판금 관련 코드는 프로젝트에 없다 (`isSheetMetal`, `flatPattern`, `SheetMetal` 검색 결과 0건). 판금 바디도 그냥 일반 솔리드로 처리된다.

1. **기준면 = 가장 큰 평면 하나** — `nestfusion/bridge.py:269-273`. 사용자가 면을 고르지 않으면 평면 중 면적 최대인 면을 고른다. L자·U자 브래킷이면 플랜지 하나의 면만 잡힌다. 그 면의 루프(`bridge.py:286-291`)가 외곽이 되므로 **다른 플랜지·굽힘부는 네스팅 외곽에서 빠진다**. 펼친 길이(전개 길이)도 아니다.
2. **두께 = 그 면 법선 방향 OBB 높이** — `bridge.py:297-299`. `getOrientedBoundingBox(body, u, v)`의 `height`를 두께로 쓴다. 굽힌 바디는 법선 방향으로 플랜지 높이까지 포함되므로 2 mm 판이 예컨대 50 mm로 읽힌다.
3. 이 잘못된 두께가 원판 두께로 퍼진다 — `demo/server.py:441-452`. 원판에 놓인 파트들의 `thickness_mm` 중 **최댓값**을 원판 두께로 채운다. 굽힌 파트 하나가 원판 전체 두께를 부풀린다. 두께별 그룹(`demo/index.html:670-671`, `932`)도 잘못 나뉜다.
4. 적용 시 원본 3D 바디를 그대로 복사·배치 — `bridge.py:467-479` (`tbm.copy(body)` + `placement_matrix`). 굽힌 바디는 원판 위로 튀어나온 접힌 형태로 놓이고, 네스팅 외곽(플랜지 하나)과 실제 점유 면적이 다르다. CAM 셋업 모델(`bridge.py:745-755`)에도 접힌 바디가 들어간다.
5. 평평한(굽힘 없는) 판금 바디는 기존 로직으로 문제없다 — 가장 큰 평면이 윗면이고 OBB 높이가 두께다.

### B. 플랫 패턴을 네스팅 입력으로 쓰는 방법 (제안)

- 판별: `body.isSheetMetal` (Overview 페이지). True면 판금 경로로.
- 플랫 패턴 얻기: `comp = body.parentComponent` → `comp.flatPattern`. None이면 `comp.createFlatPattern(stationaryFace)`.
  - 주의: `createFlatPattern`은 **타임라인 피처를 추가**한다(디자인 변경). 이미 있으면 실패. 사용자 동의/되돌리기 정책 필요. 파라메트릭 디자인에서만 가능.
  - 주의: **컴포넌트당 플랫 패턴 1개**. 한 컴포넌트에 판금 바디가 여러 개면 하나만 펼칠 수 있다 → 경고 처리 필요.
- 외곽: `fp.topFace`(평면)를 기준면으로 넘기면 기존 `_body_to_part(body=fp.flatBody, face=fp.topFace)` 흐름(루프 → `project_loop`)을 거의 그대로 쓸 수 있다.
- 두께: 펼친 바디는 평평하므로 기존 OBB 방식도 맞는다. 더 확실하게는 판금 규칙 두께(`SheetMetalRule.thickness.value`, cm). 단 매뉴얼은 `activeSheetMetalRule`을 "설정"하는 예만 보여 준다 — 읽기 동작은 레퍼런스에서 확인 필요.
- 굽힘선: `fp.bendLinesBody.edges`를 2D로 투영해 원판 결과에 스케치로 남기면(마킹/스코어링, 프레스 브레이크 참고용), `getBendInfo`의 위/아래·각도를 라벨로 붙일 수 있다.
- 적용: 결과에는 `fp.flatBody`를 `tbm.copy`해서 놓으면 된다.

### C. 플랫 패턴 경로의 미확인 위험

- `flatBody`·`topFace`는 디자인이 아니라 별도 `FlatPatternProduct` 쪽 엔티티일 가능성이 높다(스케치가 그 제품 컴포넌트를 거쳐야 한다는 설명에서 추정). 현재 `_resolve`는 세션 캐시(`bridge.py:346-348`)가 없으면 `self._design().findEntityByToken(token)`(`bridge.py:349-354`)으로 찾는다. `_design()`은 `DesignProductType` 제품만 본다(`bridge.py:137`). 따라서 **세션이 바뀌면 플랫 바디를 토큰으로 못 찾을 수 있다** → 원본 접힌 바디의 토큰 + "판금" 표시를 저장하고 적용 때 다시 `comp.flatPattern.flatBody`를 얻는 편이 안전. (실제 Fusion에서 검증 안 함.)
- 사용자가 플랫 패턴 환경에서 바디/면을 직접 선택한 경우 `bridge.py:263-265`의 `assemblyContext`/`nativeObject` 처리와 좌표계가 맞는지도 미검증.
- 플랫 패턴 좌표계와 디자인 좌표계의 관계는 매뉴얼에 없다. 기존 코드는 기준면 프레임으로 원점을 다시 잡으므로(`bridge.py:283`, `geom.py:80-101`) 같은 바디·같은 면에서 읽고 복사하면 문제없을 것이다.

### D. 그 밖의 페이지 (NestKit 영향 거의 없음)

- Configuration Rules: Configured Design 전용 규칙 API. 네스팅과 무관. 다만 구성마다 판금 두께가 바뀌는 디자인이라면 활성 구성 기준으로 읽힌다는 점만 유의.
- Electronics: 읽기 전용 PCB API(내부 단위 1/320000 mm). PCB 외곽을 네스팅하려면 `Board`의 보드 형상을 읽을 수는 있겠지만 현재 범위 밖.
- Volumetric: 암시적 모델 → 메시 바디. 메시 바디는 BRep 솔리드가 아니므로 `bridge.py:266`의 `isSolid` 검사 이전에 BRepBody cast 단계에서 걸러진다(메시는 `MeshBody`라 `BRepBody.cast`가 None, `bridge.py:153`). 네스팅 입력 대상 아님.


---

