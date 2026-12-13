#include "authority.hpp"
#include "policy.hpp"
#include "readers2.hpp"
#include "data/data.hpp"
#include "data/fake.hpp"
#include <cassert>
#include <cstdio>
#include <string>

using namespace b2;
constexpr uint32_t epochTime = 1800000000;

/// No contacts. Capture every decision, including transient assertions during a callback.
struct Model {
  Station state{1,1};
  Scan s{};
  bool output=false, ok=true, permit=true, late=false, blocked=false;
  uint32_t high=0, delay=0;
  uint64_t virtualTime=0;
  std::vector<b1::Packet> log;
  Model() {
    s.utc=epochTime; s.readers=s.power=s.ready=true;
  }
  bool healthy() const { return ok; }
  bool admitting() const { return permit; }
  void drop() { output=false; }
  bool append(const b1::Packet &p) {
    virtualTime+=delay;
    if (blocked) return false;
    log.push_back(p);
    return true;
  }
  bool retain(const b1::Packet &) { return !blocked; }
  bool apply(bool want,bool alarm,const Scan &,bool) {
    assert(!(want && alarm));
    if (late && want) return false;
    if (want) ++high;
    output=want; return true;
  }
  uint64_t now() const { return virtualTime; }
  void scan(unsigned step=1, bool valid=true) {
    virtualTime+=step;
    s.now=virtualTime;
    if (valid) s.evidenceAt=s.now;
    state.step(s,*this);
    s.ticket=0; s.piece=s.reject=false;
  }
  void span(unsigned ms) {
    while (ms>=10) { scan(10); ms-=10; }
    if (ms) scan(ms);
  }
  void prepare(bool held=false) {
    span(80); s.end=true; span(80); s.end=false; span(200);
    assert(state.phase()==Station::Phase::Card && !output);
    s.held=s.policy=true; s.person=101; s.arm=held; span(100);
    assert(state.wantsQR()); s.ticket=401; scan(); span(120);
    assert(state.phase()==Station::Phase::Arm && !output);
  }
  void authorize() { prepare(); s.arm=true; span(70); assert(output); }
};

void initial() {
  for (unsigned mask=0; mask<4096; ++mask) {
    Model m;
    auto &s=m.s;
    s.power=mask&1; s.fault=mask&2; s.trip=mask&4; s.held=mask&8; s.ready=mask&16;
    s.arm=mask&32; s.end=mask&64; s.run=mask&128; s.policy=mask&256;
    s.person=(mask&512)?101:0; s.readers=mask&1024; m.permit=mask&2048;
    for(unsigned k=0;k<100;++k) { s.ticket=401; m.scan(10); }
    assert(!m.high && !m.output);
  }
  std::puts("BOOT 4096 static sets x 100 scans, including held buttons and retained card");
}

void grants() {
  Model supervisor; supervisor.authorize();
  supervisor.state.inhibit(supervisor);
  const auto status=supervisor.state.packet(b1::Heartbeat,supervisor.s);
  assert(!supervisor.output && (status[2] & b1::FaultFlag) && !(status[2] & b1::Permission));
  supervisor.span(300);
  assert(!supervisor.state.granted() && !supervisor.output);
  std::puts("Supervisor stop clears physical request and telemetry authorization");
  for (unsigned loss=0;loss<14;++loss) {
    Model m;
    m.authorize(); const unsigned before=m.high;
    auto &s=m.s; auto save=s;
    switch(loss) {
      case 0: s.power=false; break;
      case 1: s.trip=true; break;
      case 2: s.held=false; break;
      case 3: s.fault=true; break;
      case 4: s.ready=false; break;
      case 5: s.person=222; break;
      case 6: s.policy=false; break;
      case 7: s.utc=0; break;
      case 8: m.permit=false; break;
      case 9: m.ok=false; break;
      case 10: s.readers=false; break;
      case 11: s.meterFault=true; break;
      case 12: s.end=true; break;
      case 13: s.evidenceAt=s.now-500; break;
    }
    m.scan(1,false); assert(!m.output);
    s=save; m.permit=m.ok=true;
    for (unsigned i=0;i<400;++i) { s.arm=i%24<12; s.ticket=401; m.scan(10); }
    assert(!m.output && before==m.high);
  }
  std::puts("T09 14 observed vetoes independent of credential, no permission return");
  for (unsigned gap=1; gap<50;++gap) {
    Model m; m.prepare(true); m.s.arm=false; m.scan();
    m.span(gap-1);
    m.s.arm=true; m.span(110);
    assert(!m.high);
    m.s.arm=false; m.span(100); m.s.arm=true; m.span(100); assert(m.output);
  }
  std::puts("T10 49 short ARM release intervals refused, clean second press accepted");
  for (unsigned failure=0; failure<5; ++failure) {
    Model m; m.prepare(); m.s.arm=true;
    if (failure==0) m.blocked=true;
    if (failure==1) m.delay=900;
    if (failure==2) m.late=true;
    if (failure==3) m.delay=16;
    if (failure==4) { m.scan(16); }
    m.span(80);
    assert(!m.output && !m.high && m.state.locked());
  }
  std::puts("T13 write failure, 900 and 16 ms delay, late GPIO veto and scan gap blocked");
  Model expired; expired.authorize();
  expired.span(899980); assert(expired.output);
  expired.s.run=true; expired.scan(10);
  assert(!expired.output && expired.state.phase()==Station::Phase::Closing);
  Model closing; closing.authorize(); closing.s.run=true; closing.scan();
  closing.s.run=false; closing.s.end=closing.s.piece=true; closing.scan();
  closing.s.end=false; closing.s.reject=true; closing.scan(); closing.span(1999);
  assert(closing.log.back()[1]!=b1::End);
  closing.s.measuring=true; closing.span(200); closing.s.measuring=false; closing.span(2000);
  const auto &end=closing.log.back();
  assert(end[1]==b1::End && b1::word(&end[28])==1 && b1::word(&end[32])==1);
  for (unsigned offset=1; offset<2000; ++offset) {
    Model fault; fault.authorize(); fault.s.end=true; fault.scan();
    fault.s.end=fault.s.arm=fault.s.held=false;
    fault.span(offset-1); fault.s.fault=true; fault.scan();
    fault.s.fault=false; fault.span(2200);
    assert(fault.state.phase()==Station::Phase::Inhibit && !fault.output);
    unsigned faults=0;
    for(auto &p:fault.log) faults+=p[1]==b1::Fault;
    assert(faults==1);
  }
  Model normal; normal.authorize(); normal.s.end=true; normal.scan();
  normal.s.end=normal.s.arm=normal.s.held=false; normal.span(2200);
  assert(normal.state.phase()==Station::Phase::Card && !normal.output);
  std::puts("1999 faults during closing retained, empty holder after clean END accepted");
  std::puts("P06/07 late reject included, deadline prevails at simultaneous RUN");
}

struct Port {
  std::deque<uint8_t> bytes;
  bool fault=false;
  unsigned writes=0;
  uint8_t request=0;
  bool available() const {return !bytes.empty();}
  bool error(){bool e=fault;fault=false;return e;}
  bool quiet() const {return !available();}
  bool sent() const {return true;}
  int read(){assert(available());int c=bytes.front();bytes.pop_front();return c;}
  bool write(const uint8_t *b,size_t n) {
    assert(!available()); ++writes;
    request=n>6 ? b[6] : 0;
    return true;
  }
  void reply(std::initializer_list<uint8_t> body) {
    uint8_t n=body.size(),v=0;
    bytes.insert(bytes.end(),{0,0,255,0,255,0,0,0,255,n,uint8_t(-n)});
    for(auto b:body){bytes.push_back(b);v-=b;}
    bytes.push_back(v); bytes.push_back(0);
  }
};
void tickets() {
  auto resolve=[](const char *s){
    return lookup(reinterpret_cast<const uint8_t *>(s),36,true);
  };
  const std::string full=std::string("\x04\x00\x24",3)+"WO1-00000000000000000000000000000001";
  assert(full.size()==39);
  for (unsigned i=0;i<299;++i) {
    Ticket t; Port p;
    assert(!t.step(p,true,10,resolve)); assert(!t.step(p,true,130,resolve));
    p.bytes.insert(p.bytes.end(),full.begin(),full.begin()+(i<39?i:39));
    assert(!t.step(p,true,200,resolve));
    if (i>=39 && i<295) p.bytes.push_back(uint8_t(i-39));
    if (i==295) p.fault=true;
    if (i==296) p.bytes.insert(p.bytes.end(),512,'?');
    assert(!t.step(p,i!=297,299,resolve));
    uint32_t id=t.step(p,true,400,resolve);
    assert(id==(i==298?401u:0u));
  }
  Ticket noise; Port p;
  for (unsigned i=0; i<16384;++i) {
    p.bytes.insert(p.bytes.end(),64,'X');
    assert(!noise.step(p,true,i,resolve));
  }
  ScannerProfile init;
  for (unsigned i=0;i<5;++i) {
    if (!i) init.service(p,1200);
    assert(p.writes==i+1);
    p.bytes.insert(p.bytes.end(),{2,2,0,0,0,0,0});
    init.service(p,1200+(i+1)*50);
  }
  assert(init.ready());
  std::puts("T11 39 prefixes, 256 surplus byte values, overflow, change and 1 MiB noise refused");
}

void credentials() {
  for (unsigned trial=0;trial<7;++trial) {
    Credential c; Port p;
    auto poll=[&](uint64_t now, bool held=true) {
      c.step(p,held,now,[](const uint8_t* uid,size_t n){return lookup(uid,n,false);});
      return c.current();
    };
    auto answer=[&](){p.reply({0xd5,0x4b,1,1,0,4,0,4,1,2,3,4});};
    poll(0); poll(250); poll(270); assert(p.writes==2);
    p.reply({0xd5,0x15}); poll(280); poll(290); assert(p.writes==3);
    p.reply({0xd5,0x33}); poll(300); poll(310); assert(p.writes==4);
    if (trial==0) {
      p.reply({0xd5,0x4b,0}); poll(320); poll(330);
      p.bytes.insert(p.bytes.end(),96,0x7e); answer(); assert(!poll(560));
      assert(!poll(561) && !poll(580) && p.writes==4);
      continue;
    }
    if (trial==6) p.reply({0xd5,0x4b,1,1,0,4,0,4,1,2,3,4,0x00});
    else answer();
    if (trial==1) p.bytes.push_back(1);
    if (trial==2) p.fault=true;
    if (trial==3) p.bytes[p.bytes.size()-2]++;
    if (trial==4) p.bytes.insert(p.bytes.end(),600,0);
    assert(!poll(320)); uint32_t user=poll(330);
    assert(user==(trial==5?101u:0u));
    assert(!poll(340,false));
  }
  for(unsigned n=0;n<256;++n) {
    b1::PnFrame parser;
    uint8_t head[]={0,0,255,uint8_t(n),uint8_t(-n)};
    for(auto b:head) parser.feed(b);
    for(unsigned i=0;i<256;++i) parser.feed(uint8_t(i));
  }
  assert(permits(101,401,epochTime) && !permits(101,402,epochTime) &&
         !permits(101,401,4102444800u) && !permits(102,0,epochTime));
  std::puts("T12 old queued reply, bad checksum and unsolicited bytes refused, 256 PN lengths bounded");
}

void supervision() {
  Clock ok, jump, frozen, lag;
  for(unsigned t=0;t<3600000;t+=200) {
    ok.observe(epochTime+t/1000,0xfffffff0ULL+t,epochTime);
    if(t>=2000) assert(ok.utc(0xfffffff0ULL+t)==epochTime+t/1000);
  }
  jump.observe(epochTime,0,0); jump.observe(epochTime+86400,250,0);
  assert(jump.bad() && !jump.utc(250));
  for(unsigned t=0;t<2000;t+=200) frozen.observe(epochTime,t,0);
  assert(frozen.bad() && !frozen.utc(0x1000001a0ULL));
  lag.observe(epochTime,0,epochTime+1); assert(lag.bad());
  Clock cold, approved(epochTime-60);
  cold.observe(epochTime,0,epochTime-86400); assert(cold.bad());
  approved.observe(epochTime,0,epochTime-86400); assert(!approved.bad());
  Clock outdated(epochTime-301);
  outdated.observe(epochTime,0,0);
  assert(outdated.bad());
  Meter m; m.prime(UINT32_MAX,0);
  assert(!m.step(false,UINT32_MAX,15)); assert(!m.step(true,UINT32_MAX,20));
  assert(!m.step(true,0,21)); assert(m.step(true,0,30)==1);
  assert(!m.step(false,0,55)); assert(!m.step(false,0,70));
  uint64_t t=4294988;
  assert(!m.step(true,1,t)); assert(m.step(true,1,t+10)==1);
  assert(m.step(true,2,t+11)<0);
  Meter x; x.prime(0,1); x.step(false,0,20); x.step(true,1,30);
  assert(x.step(false,1,35)<0);
  std::puts("P02/P03/P10/P11 short pulses vetoed, sparse and wrapping counts, RTC rollback and leap");
}

/// Exercise both serial parsers, grant ordering, FRAM writes and interrupted recovery.
struct Fixture {
  Fake f;
  Data<Fake> log{f};
  bool pin=false;
  bool healthy() const { return log.healthy(); }
  bool admitting() const { return log.admitting(); }
  bool append(const b1::Packet &p) { return log.append(p); }
  bool retain(const b1::Packet &p) { return log.retain(p); }
  uint64_t now() const { return f.now(); }
  void drop() { pin=false; }
  bool apply(bool p,bool,const Scan &,bool) {
    if (p) assert(log.recovered()); // Active session is durable before a logical request.
    pin=p; return true;
  }
};

void serialToFram() {
  for (bool torn:{false,true}) {
    Fixture hw;
    Station s(1,1);
    Scan sample;
    sample.power=sample.readers=sample.ready=true;
    sample.utc=epochTime;
    assert(hw.log.begin(1,1) && hw.log.append(s.packet(b1::Boot,sample)));
    Port nfc, qr;
    Credential card;
    Ticket ticket;
    for (unsigned t=0;t<=3000;t+=5) {
      sample.now=hw.f.ms=500+t;
      sample.utc=epochTime+t/1000;
      sample.end=t>=100 && t<200;
      sample.held=t>=500;
      if (nfc.request==0x14) nfc.reply({0xd5,0x15});
      if (nfc.request==0x32) nfc.reply({0xd5,0x33});
      if (nfc.request==0x4a) nfc.reply({0xd5,0x4b,1,1,0,4,0,4,1,2,3,4});
      nfc.request=0;
      card.step(nfc,sample.held,sample.now,[](const uint8_t *uid,size_t n){
        return lookup(uid,n,false);
      });
      if (t==1100) {
        const std::string frame=std::string("\x04\x00\x24",3)+"WO1-00000000000000000000000000000001";
        qr.bytes.insert(qr.bytes.end(),frame.begin(),frame.end());
      }
      sample.person=card.current(); sample.evidenceAt=card.stamp();
      sample.ticket=ticket.step(qr,s.wantsQR() && sample.person==s.operatorId(),sample.now,
          [](const char *code){return lookup(reinterpret_cast<const uint8_t *>(code),36,true);});
      sample.policy=permits(sample.person,sample.ticket?sample.ticket:s.workOrder(),sample.utc);
      sample.arm=t>=1500 && t<1600;
      sample.run=t>=1700;
      sample.piece=t>=1800 && t<=2600 && !(t%100);
      sample.reject=t==2800;
      if (torn && t==1550) hw.f.bytes=20;
      s.step(sample,hw);
      assert(hw.pin==(!torn && t>=1550));
      hw.log.tick(sample.now,s.packet(b1::Heartbeat,sample));
    }
    hw.f.reboot();
    Station after(1,1);
    Data<Fake> recovered(hw.f);
    assert(recovered.begin(1,1));
    assert(!after.granted() && !recovered.admitting() && recovered.recovered()==!torn);
    assert(recovered.append(after.packet(b1::Boot,sample,recovered.recovered())));
    b1::Packet last;
    assert(recovered.read(recovered.last(),last));
    assert(!(last[2]&b1::Permission) && bool(last[2]&b1::Recovery)==!torn);
    if (!torn) {
      assert(b1::word(&last[16])==101 && b1::word(&last[20])==401);
      assert(b1::word(&last[24])==1 && b1::word(&last[28])==9 && b1::word(&last[32])==1);
    }
  }
  std::puts("Serial UID + QR -> policy -> FRAM before grant, torn OPEN refused, reboot blocked");
}

void anchorRestart() {
  Fake media;
  Station idle(1,1);
  Scan s;
  {
    Data<Fake> original(media);
    s.utc=epochTime-86400;
    assert(original.begin(1,1) && original.append(idle.packet(b1::Boot,s)));
  }
  media.reboot();
  {
    Data<Fake> service(media);
    assert(service.begin(1,1));
    Clock reviewed(epochTime-20);
    for(unsigned t=0;t<=1600;t+=200) {
      reviewed.observe(epochTime+t/1000,t,service.floor());
      s.utc=reviewed.utc(t);
      assert(bool(s.utc)==(t>=1500));
    }
    assert(service.append(idle.packet(b1::Boot,s)));
    assert(service.floor()==epochTime+1);
  }
  media.reboot();
  Data<Fake> standard(media);
  assert(standard.begin(1,1) && standard.floor()==epochTime+1);
  Clock regular;
  regular.observe(epochTime+2,0,standard.floor());
  assert(!regular.bad());
  std::puts("Verified UTC survives service reboot without a grant or a work order");
}

int main() {
  anchorRestart();
  initial(); grants(); tickets(); credentials(); supervision(); serialToFram();
}
