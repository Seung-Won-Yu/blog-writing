"""Probe one private, fixed child task; never change the global start method."""
import argparse
import json
import multiprocessing as mp
import platform


def square(sender):
    try:
        sender.send(4 * 4)
    finally:
        sender.close()


def probe(method):
    context = mp.get_context(method)
    receiver, sender = context.Pipe(duplex=False)
    child = context.Process(target=square, args=(sender,))
    try:
        child.start()
        sender.close()
        if not receiver.poll(8):
            raise TimeoutError("no result within 8 seconds")
        value = receiver.recv()
        child.join(2)
        if child.is_alive() or child.exitcode != 0 or value != 16:
            raise RuntimeError("result or child exit check failed")
        return {"method": method, "result": value, "exitcode": child.exitcode}
    finally:
        sender.close()
        receiver.close()
        if child.pid is not None:
            # This child has only its private pipe, no shared application state.
            if child.is_alive():
                child.terminate()
                child.join(2)
            if child.is_alive():
                child.kill()
                child.join(2)
            if not child.is_alive():
                child.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--method", choices=("spawn", "forkserver", "all"), default="all")
    args = parser.parse_args()
    available = mp.get_all_start_methods()
    print(json.dumps({"python": platform.python_version(), "os": platform.system(),
                      "default": mp.get_start_method(), "available": available}))
    methods = ("spawn", "forkserver") if args.method == "all" else (args.method,)
    failed = False
    for method in methods:
        if method not in available:
            print(json.dumps({"method": method, "status": "unsupported"}))
            continue
        try:
            print(json.dumps(probe(method)))
        except (OSError, EOFError, TimeoutError, RuntimeError) as exc:
            failed = True
            print(json.dumps({"method": method, "status": "failed", "reason": str(exc)}))
    return int(failed)


if __name__ == "__main__":
    mp.freeze_support()
    raise SystemExit(main())
