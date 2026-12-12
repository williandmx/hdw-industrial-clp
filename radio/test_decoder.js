// Run from the project root using node radio/test_decoder.js [firmware-vector].
"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const context = {};
vm.runInNewContext(fs.readFileSync(__dirname + "/decoder.js", "utf8"), context);
const decode = (bytes, fPort = 10) => context.decodeUplink({bytes, fPort});
const golden = "0202170100000001000000026b49d2000000006500000385000000000000000000000000";
if (process.argv.length > 2) assert.equal(process.argv[2], golden);
const vector = Array.from(Buffer.from(golden, "hex"));
assert.deepEqual(JSON.parse(JSON.stringify(decode(vector).data)), {
    version: 2, kind: 2, flags: 23, station: 1, epoch: 1, seq: 2, utc: 1800000000,
    operator: 101, order: 901, run_s: 0, total: 0, rejects: 0
});
const wide = vector.slice();
wide.fill(255, 4);
for (const key of ["epoch", "seq", "utc", "operator", "order", "run_s", "total", "rejects"]) {
    assert.equal(decode(wide).data[key], 4294967295);
}
assert.ok(decode(vector, 11).errors);
assert.ok(decode(vector.slice(1)).errors);
for (const [offset, value] of [[0,1], [1,6], [1,3], [2,64], [2,22], [3,26], [7,0],
    [11,0], [19,0], [30,-1], [31,256], [33,2.5]]) {
    const broken = vector.slice();
    broken[offset] = value;
    assert.ok(decode(broken).errors);
}
const heartbeat = [2,0,32,25,0,0,0,1,...new Array(28).fill(0)];
assert.equal(decode(heartbeat).data.seq, 0);
heartbeat[2] = 0;
assert.ok(decode(heartbeat).errors);
