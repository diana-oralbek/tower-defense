class MinHeap:
    def __init__(self) -> None:
        self._data: list[tuple] = []
        self._counter: int = 0
        self.ops: int = 0  # counter for pop + push

    def __len__(self) -> int:
        return len(self._data)

    def is_empty(self) -> bool:
        return len(self._data) == 0

    def peek(self):
        if not self._data:
            raise IndexError("peek from empty MinHeap")
        _, _, item = self._data[0]
        return item

    def push(self, priority, item) -> None:
        entry = (priority, self._counter, item)
        self._counter += 1
        self._data.append(entry)
        self.ops += 1
        self._sift_up(len(self._data) - 1)

    def pop(self):
        if not self._data:
            raise IndexError("pop from empty MinHeap")
        self.ops += 1
        top = self._data[0]
        last = self._data.pop()
        if self._data:
            self._data[0] = last
            self._sift_down(0)
        _, _, item = top
        return item

    def items(self) -> list:
        """copy of inner arary"""
        result = []
        for _, _, item in self._data:
            result.append(item)
        return result

    def _sift_up(self, idx: int) -> None:
        while idx > 0:
            parent = (idx - 1) // 2
            if self._data[idx][:2] < self._data[parent][:2]:
                self._data[idx], self._data[parent] = self._data[parent], self._data[idx]
                idx = parent
            else:
                break

    def _sift_down(self, idx: int) -> None:
        size = len(self._data)
        while True:
            smallest = idx
            left = 2 * idx + 1
            right = 2 * idx + 2

            if left < size and self._data[left][:2] < self._data[smallest][:2]:
                smallest = left
            if right < size and self._data[right][:2] < self._data[smallest][:2]:
                smallest = right

            if smallest != idx:
                self._data[idx], self._data[smallest] = self._data[smallest], self._data[idx]
                idx = smallest
            else:
                break


class ArrayQueue:

    def __init__(self, capacity: int = 1024) -> None:
        if capacity < 1:
            raise ValueError("capacity must be >= 1")
        self.capacity: int = capacity
        self._buf: list = [None] * capacity
        self.head: int = 0
        self.tail: int = 0
        self.count: int = 0

    def __len__(self) -> int:
        return self.count

    def is_empty(self) -> bool:
        return self.count == 0

    def enqueue(self, item) -> None:
        if self.count == self.capacity:
            self._resize(self.capacity * 2)
        self._buf[self.tail] = item
        self.tail = (self.tail + 1) % self.capacity
        self.count += 1

    def dequeue(self):
        if self.count == 0:
            raise IndexError("dequeue from empty ArrayQueue")
        item = self._buf[self.head]
        self._buf[self.head] = None
        self.head = (self.head + 1) % self.capacity
        self.count -= 1
        return item

    def peek(self):
        if self.count == 0:
            raise IndexError("peek from empty ArrayQueue")
        return self._buf[self.head]

    def snapshot(self) -> list:
        result = []
        idx = self.head
        for _ in range(self.count):
            result.append(self._buf[idx])
            idx = (idx + 1) % self.capacity
        return result

    def _resize(self, new_capacity: int) -> None:
        new_buf = [None] * new_capacity
        idx = self.head
        for i in range(self.count):
            new_buf[i] = self._buf[idx]
            idx = (idx + 1) % self.capacity
        self._buf = new_buf
        self.capacity = new_capacity
        self.head = 0
        self.tail = self.count


class ChainedHashTable:
    def __init__(self, capacity: int = 16, max_load: float = 0.75) -> None:
        if capacity < 1:
            raise ValueError("capacity must be >= 1")
        if max_load <= 0:
            raise ValueError("max_load must be > 0")
        self.capacity: int = capacity
        self.max_load: float = max_load
        self._buckets: list[list[tuple]] = [[] for _ in range(capacity)]
        self._size: int = 0
        self.collisions: int = 0

    def __len__(self) -> int:
        return self._size

    def _hash_index(self, key, capacity: int | None = None) -> int:
        cap = self.capacity if capacity is None else capacity
        if isinstance(key, int) and not isinstance(key, bool):
            h = (key * 2654435761) & 0xFFFFFFFF
            return h % cap
        if isinstance(key, str):
            h = 2166136261
            for ch in key:
                h ^= ord(ch)
                h = (h * 16777619) & 0xFFFFFFFF
            return h % cap
        raise TypeError("Key must be int or str")

    def _load_factor(self) -> float:
        return (self._size + 1) / self.capacity

    def put(self, key, value) -> None:
        if self._load_factor() > self.max_load:
            self._rehash(self.capacity * 2)

        idx = self._hash_index(key)
        bucket = self._buckets[idx]

        for i, (existing_key, _) in enumerate(bucket):
            if existing_key == key:
                bucket[i] = (key, value)
                return

        if len(bucket) > 0:
            self.collisions += 1

        bucket.append((key, value))
        self._size += 1

    def get(self, key, default=None):
        idx = self._hash_index(key)
        bucket = self._buckets[idx]
        for existing_key, value in bucket:
            if existing_key == key:
                return value
        return default

    def contains(self, key) -> bool:
        idx = self._hash_index(key)
        bucket = self._buckets[idx]
        for existing_key, _ in bucket:
            if existing_key == key:
                return True
        return False

    def remove(self, key) -> bool:
        idx = self._hash_index(key)
        bucket = self._buckets[idx]
        for i, (existing_key, _) in enumerate(bucket):
            if existing_key == key:
                bucket.pop(i)
                self._size -= 1
                return True
        return False

    def items(self) -> list[tuple]:
        result = []
        for bucket in self._buckets:
            for pair in bucket:
                result.append(pair)
        return result

    def snapshot(self) -> list[tuple]:
        snap = []
        for bucket in self._buckets:
            copied_bucket = []
            for pair in bucket:
                copied_bucket.append(pair)
            snap.append(copied_bucket)
        return snap

    def _rehash(self, new_capacity: int) -> None:
        old_items = self.items()
        self.capacity = new_capacity
        self._buckets = [[] for _ in range(new_capacity)]
        self._size = 0
        for key, value in old_items:
            idx = self._hash_index(key, new_capacity)
            if len(self._buckets[idx]) > 0:
                self.collisions += 1
            self._buckets[idx].append((key, value))
            self._size += 1


def merge_sort(items: list, less) -> list:
    n = len(items)
    if n <= 1:
        return list(items)

    mid = n // 2
    left = merge_sort(items[:mid], less)
    right = merge_sort(items[mid:], less)

    merged = []
    i = 0
    j = 0
    left_len = len(left)
    right_len = len(right)

    while i < left_len and j < right_len:
        if less(left[i], right[j]):
            merged.append(left[i])
            i += 1
        elif less(right[j], left[i]):
            merged.append(right[j])
            j += 1
        else:
            merged.append(left[i])
            i += 1

    while i < left_len:
        merged.append(left[i])
        i += 1

    while j < right_len:
        merged.append(right[j])
        j += 1

    return merged