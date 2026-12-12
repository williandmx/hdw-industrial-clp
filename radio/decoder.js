// ChirpStack v4 JavaScript codec. The collector independently verifies raw bytes.
function decodeUplink(input) {
    const b = input.bytes;
    if (input.fPort !== 10 || !b || b.length !== 36) {
        return {errors: ["Expected B1 FPort 10 and 36 bytes"]};
    }
    for (let i = 0; i < b.length; i++) {
        if (!Number.isInteger(b[i]) || b[i] < 0 || b[i] > 255) {
            return {errors: ["Malformed byte"]};
        }
    }
    function u32(offset) {
        // Avoid signed 32-bit coercion by JavaScript bitwise operators.
        return ((b[offset] * 256 + b[offset + 1]) * 256 + b[offset + 2]) * 256 + b[offset + 3];
    }
    const d = {
        version: b[0], kind: b[1], flags: b[2], station: b[3],
        epoch: u32(4), seq: u32(8), utc: u32(12), operator: u32(16),
        order: u32(20), run_s: u32(24), total: u32(28), rejects: u32(32)
    };
    if (d.version !== 2 || ![0,1,2,3,4,5,7,10,12].includes(d.kind) || d.flags & 64 ||
        d.station < 1 || d.station > 25 || !d.epoch || (d.kind && !d.seq) ||
        (!d.utc && !(d.flags & 32)) ||
        (d.kind >= 1 && d.kind <= 4 && !(d.operator && d.order)) ||
        ([2,3].includes(d.kind) && Boolean(d.flags & 1) !== (d.kind === 2))) {
        return {errors: ["Invalid B1 observation"]};
    }
    return {data: d};
}
