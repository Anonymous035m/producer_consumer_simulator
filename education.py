"""Text for the 'How It Works' window: list of (style, text) pairs."""

SECTIONS = [
    ("h1", "How the Producer-Consumer Simulator Works"),

    ("h2", "1. The Producer-Consumer Problem"),
    ("p", "Two kinds of processes share one fixed-size buffer. Producers create items and put them into the "
          "buffer; consumers take items out and use them. The processes run concurrently and at different "
          "speeds, so the operating system must coordinate them. A producer must not add to a full buffer "
          "(overflow). A consumer must not remove from an empty buffer (underflow). Two processes must "
          "never change the buffer at the same instant (race condition)."),

    ("h2", "2. What is a bounded buffer?"),
    ("p", "A bounded buffer is a shared queue with a fixed number of slots (3 to 10 in this simulator). "
          "It is used as a circular array: IN points to the next free slot and OUT points to the oldest item. "
          "Both pointers wrap around to slot 0 after the last slot, so items leave in FIFO order."),

    ("h2", "3. What is a semaphore?"),
    ("p", "A semaphore is an integer managed by the OS that can only be changed by two atomic operations:"),
    ("code", "wait(S)    (P / down):  if S > 0 then S = S - 1\n"
              "                        else the caller BLOCKS until another process signals\n"
              "signal(S)  (V / up):    S = S + 1  and wake one blocked process"),
    ("p", "This program uses real Windows semaphores: CreateSemaphore, WaitForSingleObject and "
          "ReleaseSemaphore, implemented in the C DLL."),

    ("h2", "4. Mutual exclusion"),
    ("p", "Mutual exclusion means only one process may be inside the critical section (the code that "
          "touches the shared buffer) at a time. A binary semaphore (MUTEX, initial value 1) provides it: "
          "the first process to wait(MUTEX) sets it to 0 and enters; everybody else blocks until it is signalled back to 1."),

    ("h2", "5. EMPTY, FULL and MUTEX"),
    ("code", "EMPTY = BUFFER_SIZE   counts free slots.      A producer waits on it; a consumer signals it.\n"
              "FULL  = 0             counts filled slots.    A consumer waits on it; a producer signals it.\n"
              "MUTEX = 1             guards the buffer.      Whoever touches the buffer holds it."),
    ("p", "EMPTY + FULL always equals the buffer size (except for an instant while an operation is in "
          "progress). When EMPTY is 0 the buffer is full and producers block. When FULL is 0 the buffer is "
          "empty and consumers block."),

    ("h2", "6. How synchronization prevents race conditions"),
    ("p", "Without MUTEX, two producers could read the same IN value and write into the same slot, losing an "
          "item, or a consumer could read a slot that is half written. Because every access to the buffer "
          "happens between wait(MUTEX) and signal(MUTEX), the operations are serialised. EMPTY and FULL stop "
          "overflow and underflow without busy-waiting: a blocked thread sleeps inside the OS until it is "
          "released. The order matters too: always wait on EMPTY/FULL BEFORE MUTEX. Reversing it lets a "
          "producer hold MUTEX while waiting for space, so no consumer can ever enter - a deadlock."),

    ("h2", "7. Pseudocode"),
    ("h3", "Producer"),
    ("code", "repeat forever:\n"
              "    wait(EMPTY)        // 1. wait for a free slot\n"
              "    wait(MUTEX)        // 2. enter critical section\n"
              "    buffer[IN] = item  // 3. insert item\n"
              "    IN = (IN + 1) mod N\n"
              "    signal(MUTEX)      // 4. leave critical section\n"
              "    signal(FULL)       // 5. announce one more item"),
    ("h3", "Consumer"),
    ("code", "repeat forever:\n"
              "    wait(FULL)         // 1. wait for an item\n"
              "    wait(MUTEX)        // 2. enter critical section\n"
              "    item = buffer[OUT] // 3. remove item\n"
              "    OUT = (OUT + 1) mod N\n"
              "    signal(MUTEX)      // 4. leave critical section\n"
              "    signal(EMPTY)      // 5. announce one more free slot"),

    ("h2", "8. Using the simulator"),
    ("p", "Manual mode: press PRODUCE on a producer card or CONSUME on a consumer card. Try pressing PRODUCE "
          "when the buffer is full: the producer turns BLOCKED (orange) and stays blocked until you consume. "
          "Automatic mode: START runs every visible producer and consumer in its own thread; PAUSE stops "
          "them after their current operation; STEP runs a single operation; SPEED changes how fast they "
          "work. Each log line comes straight from the C backend, in the order it really happened. "
          "Changing the buffer capacity, or pressing Reset, wakes every blocked thread and restarts "
          "with EMPTY = capacity, FULL = 0 and MUTEX = 1."),
]
