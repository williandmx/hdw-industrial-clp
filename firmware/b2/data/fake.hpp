#pragma once
// Offline SPI/UART model used only by the tests. Not a timing or RF model.
#include <algorithm>
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <deque>
#include <string>
#include <vector>
#include "wire.hpp"

struct Fake {
  std::vector<uint8_t> fram = std::vector<uint8_t>(512 * 1024, 255);
  std::vector<uint8_t> nor = std::vector<uint8_t>(8 * 1024 * 1024, 255);
  uint8_t id = 0x0b;
  bool selected = false, f = false, wel[2]{}, sticky = false, stuckBusy = false;
  uint8_t cmd = 0;
  uint32_t n = 0, addr = 0, busy = 0, erases = 0, programmes = 0;
  int64_t bytes = -1;
  uint64_t ms = 500;
  uint64_t now() const { return ms; }
  void reboot() {
    busy = selected = wel[0] = wel[1] = false;
    bytes = -1;
    rx.clear(); tx.clear(); ms = 500;
  }
  bool select(bool framCS, bool on) {
    assert(selected != on);
    selected = on;
    if (on) {
      f = framCS;
      n = cmd = addr = 0;
    } else {
      if (cmd == 2 || cmd == 0x20) {
        assert(wel[f]);
        wel[f] = false;
        if (!f && n >= 4) {
          busy = 1;
          if (cmd == 0x20) {
            assert(addr && !(addr % 4096) && addr <= nor.size() - 4096);
            std::fill_n(nor.begin() + addr, 4096, 255);
            ++erases;
          } else ++programmes;
        }
      }
    }
    return true;
  }
  bool transfer(uint8_t out, uint8_t &in) {
    assert(selected);
    in = 0xff;
    if (!bytes) return false;
    if (bytes > 0) --bytes;
    if (!n++) {
      cmd = out;
      if (!f && busy) assert(cmd == 5);
      if (cmd == 6 || cmd == 4) wel[f] = cmd == 6;
      return true;
    }
    if (cmd == 0x9f) {
      uint8_t fid[] = {4, 0x7f, 0x49, id}, nid[] = {0xef, 0x40, 0x17};
      assert(n <= (f ? 5u : 4u));
      in = f ? fid[n - 2] : nid[n - 2];
    } else if (cmd == 5) {
      in = wel[f] ? 2 : 0;
      if (!f && busy) { in |= 1; if (!stuckBusy) --busy; }
    } else {
      assert(cmd == 2 || cmd == 3 || cmd == 0x20);
      if (n < 5) addr = (addr << 8) | out;
      else {
        auto &mem = f ? fram : nor;
        assert(addr < mem.size());
        if (cmd == 3) in = mem[addr];
        else {
          assert(cmd == 2 && wel[f]);
          if (!f) { assert(!(~mem[addr] & out)); assert(n == 5 || (addr & 255)); }
          mem[addr] = out;
        }
        ++addr;
      }
    }
    return true;
  }

  std::deque<uint8_t> rx;
  std::string tx;
  bool failTX = false;
  bool available() const { return !rx.empty(); }
  bool error() { bool e = sticky; sticky = false; return e; }
  int read() {
    assert(available());
    const int b = rx.front();
    rx.pop_front();
    return b;
  }
  bool write(const uint8_t *p, size_t len) {
    if (failTX) return false;
    assert(tx.empty() && len <= 96);
    tx.assign(reinterpret_cast<const char *>(p), len);
    return true;
  }
  void reply(const std::string &s) {
    rx.insert(rx.end(), s.begin(), s.end());
    rx.push_back('\r');
    rx.push_back('\n');
  }
};
