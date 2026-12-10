import json, subprocess, sys, threading, time

exe = sys.argv[1]
args = sys.argv[2:]

p = subprocess.Popen([exe] + args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

def send(o):
    data = (json.dumps(o) + "\n").encode()
    p.stdin.write(data)
    p.stdin.flush()
    print(">>", json.dumps(o)[:220], flush=True)

def reader():
    for line in p.stdout:
        try:
            print("<<", line.decode(errors="replace").rstrip()[:900], flush=True)
        except Exception as e:
            print("<< decode error", e, flush=True)

threading.Thread(target=reader, daemon=True).start()

send({"jsonrpc": "2.0", "id": 1, "method": "initialize",
      "params": {"clientInfo": {"name": "probe", "version": "0.0.1"}}})
time.sleep(2.0)
send({"jsonrpc": "2.0", "method": "initialized", "params": {}})
time.sleep(0.6)
send({"jsonrpc": "2.0", "id": 2, "method": "configRequirements/read", "params": {}})
time.sleep(4.0)

try:
    p.terminate()
    p.wait(timeout=5)
except Exception:
    pass

err = p.stderr.read().decode(errors="replace")
print("--- stderr tail ---")
print(err[-1500:])
