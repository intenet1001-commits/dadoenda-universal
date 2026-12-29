# 다된다 유니버셜

Mac에서 자주 쓰는 대상과 연결된 Android·iPhone을 한 화면에서 다루는 앱입니다.

## 실행

macOS 13 이상에서 실행합니다. 소스에서 빌드하려면 Swift 5.9 이상이 포함된 Xcode 또는 Command Line Tools가 필요합니다.

```sh
bash "다된다 유니버셜/build.sh"
open "다된다 유니버셜/dist/다된다 유니버셜.app"
```

빌드 스크립트는 Apple Silicon과 Intel용 실행 파일을 담은 로컬 개발용 앱을 만듭니다.

## 사용

- **바로가기**에서 Mac 앱, 파일·폴더, 웹사이트를 추가합니다. 이름을 누르면 열리고 오른쪽 메뉴에서 편집하거나 바로가기를 삭제할 수 있습니다.
- **Android**에서 USB 디버깅을 허용한 기기를 선택합니다. 홈으로 이동, 뒤로 가기, 기기 설정 열기, 화면 캡처를 지원합니다. [Android SDK Platform-Tools](https://developer.android.com/tools/releases/platform-tools)의 `adb`가 필요합니다.
- **iPhone**에서 USB로 연결하고 신뢰한 기기를 선택합니다. 설치 앱을 검색해 열거나 화면을 캡처할 수 있습니다. 기기 검색과 앱 열기에는 [Xcode의 devicectl](https://developer.apple.com/documentation/xcode/interacting-with-devices-using-the-command-line), 캡처에는 [pymobiledevice3](https://doronz88.github.io/pymobiledevice3/guides/cli-recipes/)가 필요합니다. 제어 작업은 기기 잠금 해제와 개발자 모드가 필요할 수 있습니다.
- 화면을 캡처하면 PNG 저장 위치를 선택할 수 있습니다. 휴대폰이 목록에 나타나지 않으면 데이터 케이블로 다시 연결하고 해당 카드의 새로고침을 누릅니다.

`adb`는 기본 SDK 경로, Homebrew 경로, `PATH`에서 찾습니다. `pymobiledevice3`는 테스트폰 프로젝트의 기존 작업 환경(`~/.cache/phone-test/venv`), 사용자 실행 파일 디렉터리, Homebrew 경로, `PATH`에서 찾습니다.

## 휴대폰 연결 준비

왼쪽 **연결 준비**에서 **안드로이드**, **아이폰**, **둘 다** 중 하나를 고릅니다.

- **한 번에 설치**는 연결 도구와 `dadoenda-universal` 스킬을 준비합니다. 설치 진행 상황과 휴대폰에서 눌러야 할 단계를 사진으로 확인할 수 있습니다.
- **내장 AI 터미널**과 **앱 열고 프롬프트 복사** 버튼은 선택한 AI의 로컬 스킬을 먼저 준비합니다. 복사한 지시는 Claude의 **Code** 탭이나 Codex의 **로컬 프로젝트**에서 새 대화에 붙여 넣습니다.
- 로컬 터미널에서도 Claude Code의 `/dadoenda-universal` 또는 Codex의 `$dadoenda-universal`로 스킬을 직접 호출할 수 있습니다.
- Android가 잡히지 않으면 같은 화면에서 USB 연결과 ADB 인증 상태를 확인합니다. iPhone은 신뢰, 개발자 모드, Xcode 구성 및 WebDriverAgent 준비를 안내합니다.

Mac용 설정 도구는 앱에 포함됩니다. 연결 준비의 선택과 상태는 유니버셜에 따로 저장하며, 설치된 SDK와 Python 작업 환경은 다된다 폰과 함께 사용합니다.

바로가기는 `~/Library/Application Support/DadoendaUniversal/shortcuts.json`에 저장됩니다. 기기 선택은 앱을 다시 열면 초기화됩니다.

## 테스트

```sh
swift test --package-path "다된다 유니버셜"
```
