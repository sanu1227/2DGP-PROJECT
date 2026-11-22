# 게임 효과음

게임은 이 폴더의 44.1kHz·16비트 모노 PCM WAV를 사용합니다. BGM은 기존 MP3 두 곡을 계속 사용합니다. 설치와 가동, 도면 연결과 통전, 기록 시작과 완료를 서로 다른 소리로 구별합니다.

| 원본 | 저작자 · 라이선스 | 적용 |
| --- | --- | --- |
| [50 RPG Sound Effects](https://opengameart.org/content/50-rpg-sound-effects) | Kenney · CC0 | 발걸음, 문, 걸쇠, 장비, 옷과 주머니, 책 |
| [Fantasy Sound Effects](https://opengameart.org/content/fantasy-sound-effects-tinysized-sfx) | Vehicle · CC0 | 뼈를 표현하는 마른 나무 충돌, 공구, 자물쇠, 마찰, 물방울 |
| [Different Steps](https://opengameart.org/content/different-steps-on-wood-stone-leaves-gravel-and-mud) | TinyWorlds · CC0 | 석재 발걸음과 짧은 돌 충돌 |
| [Opening and Closing a Map Sounds](https://opengameart.org/content/opening-and-closing-a-map-sounds) | Spring Spring · CC0 | 두꺼운 도면을 펴고 접는 소리 |
| [Loopable Dungeon Ambience](https://opengameart.org/node/29778) | JaggedStone · CC0 | 방별 던전 잔향 |
| [Fire Crackling](https://opengameart.org/content/fire-crackling) | AntumDeluge · CC0 | 왕좌실의 화로 |
| [Breathing Tired](https://opengameart.org/content/breathing-tired) | mikeask · CC0 | 수리공의 들숨, 날숨과 힘주는 숨 |
| [Bird Chirping Sounds](https://opengameart.org/content/bird-chirping-sounds) | syncopika · CC0 | 엔딩의 새벽 새소리 |

마력음, 기록음, 되돌리기 보조음, 복구 완료음은 [Jfxr](https://jfxr.frozenfractal.com/)로 제작했습니다. 설정을 수정하려면 Jfxr에서 **Open**을 눌러 [presets](presets)의 .jfxr 파일을 열면 됩니다. 복구 완료 효과음은 종이 도장과 새로 만든 성공음을 섞었습니다.

원본 녹음은 수정 없이 보존합니다. 효과음을 다시 만들려면 원본을 별도 폴더에 내려받아 FFmpeg로 44,100Hz·16비트 모노 PCM WAV로 변환합니다. Jfxr에서 내보낸 WAV는 또 다른 폴더에 둡니다. 저장소에서 아래 명령을 실행합니다. 자르는 위치, 길이, 음량과 혼합 비율은 편집 스크립트에서 확인할 수 있습니다.

    python tools/audio/build-game-sounds.py <변환한-원본-폴더> <Jfxr-WAV-폴더>

변환한 녹음의 이름은 기본적으로 확장자를 제외한 원본 파일명을 사용합니다. 아래 개별 녹음은 편집 스크립트의 이름에 맞춥니다.

| 편집 스크립트 이름 | 원본 파일명 |
| --- | --- |
| room | dungeon_ambient_1_0.ogg |
| fire | fire-1.wav |
| paper_open / paper_close | snd_use_map.wav / snd_close_map.wav |
| breath | breathing tired.wav |
| birds | birdchirping071414.wav |
