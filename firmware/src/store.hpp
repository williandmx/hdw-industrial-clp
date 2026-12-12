#pragma once
#include "journal.hpp"
#include <Preferences.h>
#include <esp_partition.h>

namespace b1 {
/// Dedicated raw event partition and atomic metadata blob in the ESP-IDF NVS.
class FlashStore {
  Preferences nvs;
  const esp_partition_t *part = nullptr;
public:
  /// Require the commissioned partition map. Never auto-format a damaged journal.
  bool begin() {
    part = esp_partition_find_first(ESP_PARTITION_TYPE_DATA,
                                    static_cast<esp_partition_subtype_t>(0x40), "b1log");
    return part && part->size == 4194304 && !part->encrypted && nvs.begin("hdwb1", false);
  }
  /// Load one complete metadata version.
  bool load(Cursor &c) {
    return nvs.getBytesLength("cursor") == sizeof(c) &&
           nvs.getBytes("cursor", &c, sizeof(c)) == sizeof(c);
  }
  /// Permit first-time binding only with blank metadata and fully erased storage.
  bool virgin() {
    if (nvs.isKey("cursor")) return false;
    uint8_t data[512];
    for (size_t i = 0; i < part->size; i += sizeof(data)) {
      if (esp_partition_read(part, i, data, sizeof(data)) != ESP_OK) return false;
      for (auto b : data) if (b != 0xff) return false;
    }
    return true;
  }
  /// Persist the durable cursor. Preferences commits each blob through NVS.
  bool sync(const Cursor &c) { return nvs.putBytes("cursor", &c, sizeof(c)) == sizeof(c); }
  /// Read one raw journal record.
  bool read(size_t i, Slot &slot) {
    return esp_partition_read(part, i, &slot, sizeof(slot)) == ESP_OK;
  }
  /// Erase an entire retired sector.
  bool erase(size_t i) { return esp_partition_erase_range(part, i, 4096) == ESP_OK; }
  /// Program an erased record body or its commit word.
  bool write(size_t i, const void *p, size_t len) {
    return esp_partition_write(part, i, p, len) == ESP_OK;
  }
};
}  // namespace b1
