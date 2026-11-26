"""수신기의 연결 순간과 유지 상태를 표시한다. 퍼즐 상태는 변경하지 않는다."""

RECEIVE_SECONDS = .7


class ReceiverFeedback:
    def __init__(self):
        self.reset()

    def reset(self):
        self.game = None
        self.bursts = {}
        self.powered = None

    def observe(self, game, powered, now):
        """연속 광선이 렌즈에 들어오고 나가는 시각적 접촉 이벤트를 한 번씩 처리한다."""
        if self.game is not game:
            self.reset()
            self.game = game
        arrivals = set()
        if self.powered is not None:
            self.bursts = {pos: began for pos, began in self.bursts.items()
                           if pos in powered and now - began < RECEIVE_SECONDS}
            arrivals = powered - self.powered
            self.bursts.update((pos, now) for pos in arrivals)
        self.powered = set(powered)
        return arrivals

    def progress(self, game, pos, now):
        began = self.bursts.get(pos) if self.game is game else None
        if began is None:
            return 1.0
        value = max(0.0, (now - began) / RECEIVE_SECONDS)
        if value >= 1:
            self.bursts.pop(pos)
        return min(1.0, value)
