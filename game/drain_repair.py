"""배수구의 손잡이 각도와 걸린 파편을 조작한다."""

from math import atan2, cos, degrees, dist, radians, sin

CENTER = (350, 251)
START, JAM, CLEARANCE, END = -126, -20, -60, 109
SHARD = (480, 295)


def on_arc(angle, radius):
    angle = radians(angle)
    return CENTER[0] + radius * cos(angle), CENTER[1] - radius * sin(angle)


class DrainRepair:
    def __init__(self, *, flow_reduced):
        self.flow_reduced = flow_reduced
        self.angle = START
        self.hit_jam = False
        self.shard_offset = 0
        self.shard_removed = False
        self.dragging = None
        self.last_pointer = CENTER

    @property
    def shard_loose(self):
        return self.flow_reduced and self.hit_jam and self.angle <= CLEARANCE

    @property
    def done(self):
        return self.angle == END

    def grab(self, point):
        if self.done:
            return
        if dist(point, on_arc(self.angle, 101)) <= 23:
            self.dragging = "handle"
        elif self.shard_loose and not self.shard_removed and dist(point, SHARD) <= 28:
            self.dragging = "shard"
        self.last_pointer = point

    def drag(self, point):
        if self.dragging == "handle":
            self.rotate(point)
        elif self.dragging == "shard":
            offset = self.shard_offset + point[0] - self.last_pointer[0]
            self.shard_offset = max(0, min(75, offset))
            if self.shard_offset == 75:
                self.shard_removed = True
                self.dragging = None
        self.last_pointer = point

    def rotate(self, point):
        if dist(point, CENTER) < 26 or dist(self.last_pointer, CENTER) < 26:
            return
        before = degrees(atan2(CENTER[1] - self.last_pointer[1], self.last_pointer[0] - CENTER[0]))
        after = degrees(atan2(CENTER[1] - point[1], point[0] - CENTER[0]))
        angle = self.angle + (after - before + 180) % 360 - 180
        self.angle = max(START, min(END if self.shard_removed else JAM, angle))
        self.hit_jam |= not self.shard_removed and self.angle == JAM
        if self.done:
            self.release()

    def release(self):
        self.dragging = None
        if not self.shard_removed:
            self.shard_offset = 0

    def notice(self, blocked):
        if self.done:
            return "배수 완료. 뼈 투입구를 사용할 수 있어요."
        if blocked:
            return blocked
        if self.shard_removed:
            return "파편을 뺐어요. 손잡이를 끝까지 돌리세요."
        if self.shard_loose:
            return "틈이 생겼어요. 파편을 오른쪽으로 끌어 빼세요."
        if self.hit_jam:
            return "파편에 걸렸어요. 손잡이를 조금 되돌리세요."
        return "손잡이를 잡고 점선을 따라 돌리세요."
