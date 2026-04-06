import json
import os

QUEUE_FILE = "queue.json"

def load_queue() -> list:
    if not os.path.exists(QUEUE_FILE):
        return []
    with open(QUEUE_FILE, "r") as f:
        return json.load(f)

def save_queue(queue: list):
    with open(QUEUE_FILE, "w") as f:
        json.dump(queue, f, ensure_ascii=False, indent=2)

def add_to_queue(product: dict):
    queue = load_queue()
    queue.append(product)
    save_queue(queue)

def get_next() -> dict | None:
    """Pega e remove o primeiro item da fila"""
    queue = load_queue()
    if not queue:
        return None
    item = queue.pop(0)
    save_queue(queue)
    return item

def queue_size() -> int:
    return len(load_queue())

def clear_queue():
    save_queue([])

def list_queue() -> list:
    return load_queue()
