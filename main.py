"""용사가 지나간 자리: 저장소 밖에서도 실행 가능한 진입점."""

import argparse
import sys

from game.blueprint_rooms import blueprint_rooms
from game.levels import load_levels
from game.seals import inspection_rooms


def main() -> int:
    parser = argparse.ArgumentParser(description="용사가 지나간 자리 — 기초 프로토타입")
    parser.add_argument("--stage", type=int, help="시작 로고와 타이틀을 건너뛰고 시작할 방 번호 (1부터)")
    parser.add_argument("--check", action="store_true", help="창 없이 스테이지 데이터 검사")
    parser.add_argument("--smoke-frames", type=int, help="지정 프레임만 표시한 뒤 종료 (창 검사)")
    parser.add_argument("--isometric", action="store_true", help="기존 사선 시점으로 실행")
    # 이전에 안내한 실행 명령도 본편을 시작한다.
    parser.add_argument("--blueprint-demo", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.smoke_frames is not None and args.smoke_frames < 1:
        parser.error("--smoke-frames는 1 이상이어야 합니다.")
    try:
        levels = blueprint_rooms(load_levels())
        if not args.isometric:
            levels = inspection_rooms(levels)
        if args.stage is not None and not 1 <= args.stage <= len(levels):
            parser.error(f"--stage는 1~{len(levels)} 사이여야 합니다.")
        if args.check:
            for number, level in enumerate(levels, 1):
                print(f"{number}. {level.title} ({level.width}x{level.height}) OK")
            return 0
        # 논리 검사와 테스트는 SDL 또는 화면 없이 실행할 수 있다.
        from game.view import run
        from game.progress import Progress, progress_path

        progress = None
        if args.stage is None and args.smoke_frames is None:
            progress = Progress(progress_path(), levels)
        run(levels, (args.stage or 1) - 1, args.smoke_frames,
            show_title=args.stage is None, top_down=not args.isometric,
            progress=progress)
    except ModuleNotFoundError as error:
        print(f"의존성을 불러올 수 없습니다: {error}\npython -m pip install -r requirements.txt", file=sys.stderr)
        return 1
    except (ValueError, OSError, RuntimeError) as error:
        print(f"실행 오류: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
