# 다된다 유니버셜 Windows

Windows 10·11에서 `dist/DadoendaUniversal.exe`를 실행합니다. 앱은 Windows의 .NET Framework 4.x를 사용합니다.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\Windows\build.ps1
# 설치나 실기기 없이 바로가기·기기 명령 처리 검증
powershell -NoProfile -ExecutionPolicy Bypass -File .\Windows\tests\verify.ps1
```

- **바로가기**에서 Windows 실행 파일·바로가기, 파일·폴더, 웹사이트를 추가하고 열 수 있습니다. 설정은 `%LOCALAPPDATA%\DadoendaUniversal\shortcuts.json`에 저장됩니다.
- **Android**는 [Android SDK Platform-Tools](https://developer.android.com/tools/releases/platform-tools)의 `adb.exe`가 필요합니다. `PATH`, Android SDK 기본 경로 또는 `PHONE_ADB`에서 찾습니다. USB 디버깅을 허용한 기기에서 홈·뒤로·설정과 PNG 캡처를 사용할 수 있습니다.
- **iPhone**은 [Apple Devices](https://support.apple.com/108643)가 제공하는 Apple USB 서비스와 [pymobiledevice3](https://github.com/doronz88/pymobiledevice3)가 필요합니다. Windows용 iTunes를 사용하는 경우에는 `Apple Mobile Device Service`가 설치되어 실행 중인지 확인합니다. `py -m pip install pymobiledevice3==11.74.0`으로 연결 도구를 설치한 뒤 USB로 연결하고 기기 잠금을 해제해 컴퓨터를 신뢰합니다. 앱 검색·실행과 PNG 캡처를 지원합니다. 개발자 서비스 사용 시 iOS 버전에 따라 개발자 모드와 개발자 디스크 이미지 마운트가 필요합니다. `PHONE_PMD`에 실행 파일 경로를 지정할 수 있습니다.
- **연결 준비**에서 도구 설치 여부와 준비 절차를 확인할 수 있습니다. macOS에 있는 일괄 설치, WebDriverAgent 설정, 내장 AI 터미널은 별도 이식이 필요합니다.
