#pragma once
#include <array>
#include <atomic>
#include <cstddef>
#include <cstdint>
#include <type_traits>
namespace midi_pickup::ads131m08 {
// Single-producer/single-consumer queue. One slot distinguishes full from empty.
template <typename T, std::size_t StorageCapacity>
class SpscRingBuffer {
 static_assert(StorageCapacity >= 2, "ring buffer needs two slots");
 static_assert((StorageCapacity & (StorageCapacity - 1U)) == 0U, "capacity must be power of two");
 static_assert(std::is_trivially_copyable<T>::value, "payload must be trivially copyable");
 public:
 bool tryPush(const T& value) {
  const std::uint32_t head = head_.load(std::memory_order_relaxed);
  const std::uint32_t next = (head + 1U) & kMask;
  if (next == tail_.load(std::memory_order_acquire)) { dropped_.fetch_add(1U, std::memory_order_relaxed); return false; }
  storage_[head] = value;
  head_.store(next, std::memory_order_release);
  return true;
 }
 bool tryPop(T& value) {
  const std::uint32_t tail = tail_.load(std::memory_order_relaxed);
  if (tail == head_.load(std::memory_order_acquire)) return false;
  value = storage_[tail];
  tail_.store((tail + 1U) & kMask, std::memory_order_release);
  return true;
 }
 std::uint32_t droppedCount() const { return dropped_.load(std::memory_order_relaxed); }
 static constexpr std::size_t usableCapacity() { return StorageCapacity - 1U; }
 private:
  static constexpr std::uint32_t kMask = static_cast<std::uint32_t>(StorageCapacity - 1U);
  std::array<T, StorageCapacity> storage_{};
  std::atomic<std::uint32_t> head_{0U}, tail_{0U}, dropped_{0U};
};
}
