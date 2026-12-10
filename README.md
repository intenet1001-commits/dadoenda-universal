# 다된다 유니버셜

Mac 바로가기와 Android·iPhone 연결 준비 및 제어를 제공하는 macOS 앱입니다.

```sh
bash "다된다 유니버셜/build.sh"
open "다된다 유니버셜/dist/다된다 유니버셜.app"
```

[지원 기능과 준비 환경](다된다%20유니버셜/README.md)

## Windows

[다된다 유니버셜 Windows 빌드 및 연결 방법](Windows/README.md)

## 테스트

```sh
swift test --package-path "다된다 유니버셜"
python3 -m unittest discover -s tests -p 'test_universal_onboard.py'
```
