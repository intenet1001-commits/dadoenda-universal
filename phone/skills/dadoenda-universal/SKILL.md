---
name: dadoenda-universal
description: '다된다 유니버셜에서 macOS와 USB로 연결한 Android 또는 iPhone을 준비하고 연결 문제를 점검한다. 다된다 유니버셜 연결 준비, 안드로이드가 안 잡혀, 아이폰을 신뢰하는 방법, USB 디버깅, ADB 연결, iPhone 개발자 모드, Xcode 또는 WebDriverAgent 준비를 요청할 때 사용한다. Use for Android or iPhone connection setup and USB troubleshooting in Dadoenda Universal on macOS.'
---

# 다된다 유니버셜 휴대폰 연결 준비

1. 안드로이드, 아이폰, 둘 다 중 사용자가 선택한 범위를 확인한다. 여러 기기가 연결된 경우 작업할 기기를 확인한다.
2. 설치본 위쪽 또는 앱이 복사한 요청에 있는 `env PHONE_UNIVERSAL_SETUP=1 …/bin/phone` 명령을 사용한다. 설치나 설정 변경을 요청받으면 `onboard --fix --no-page`에 `--only 맥`과 선택한 기기의 `--only 안드로이드` 또는 `--only 아이폰`을 붙인다. 현재 상태를 확인하는 요청에는 같은 명령에서 `--fix`를 뺀다.
3. 휴대폰에 USB 디버깅, 컴퓨터 신뢰, 개발자 모드 안내가 필요하면 `guide <항목>`으로 연결 준비 창에 해당 사진을 띄운다. 기기에서 한 단계씩 진행하도록 안내하고, 사용자가 마치면 같은 범위를 다시 점검한다.
4. macOS 암호, Apple 계정, 기기 암호와 신뢰 확인은 사용자가 공식 화면에서 직접 처리한다. 설치와 점검 결과를 바탕으로 끝난 항목과 남은 항목을 알려 준다.
