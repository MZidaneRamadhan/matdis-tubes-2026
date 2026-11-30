"""
algoritma.py - Ford-Fulkerson (DFS) dan Dinic's pada graf residual, plus min-cut.
Dipakai oleh maxflow_konvoi.py.
"""
import sys
from collections import deque

sys.setrecursionlimit(10000)


class Network:
    """Graf residual: edge i dan pasangan baliknya i^1."""

    def __init__(self, n):
        self.n = n
        self.g = [[] for _ in range(n)]
        self.to, self.cap = [], []

    def add_edge(self, u, v, c):
        idx = len(self.to)
        self.g[u].append(idx); self.to.append(v); self.cap.append(c)
        self.g[v].append(idx + 1); self.to.append(u); self.cap.append(0)
        return idx


def ford_fulkerson(net, s, t):
    """Ford-Fulkerson: jalur augmenting dicari dengan DFS (stack). Kembalikan (flow, jumlah_augmenting, residual)."""
    cap = net.cap[:]
    flow = augment = 0
    while True:
        parent = [-1] * net.n
        seen = [False] * net.n
        seen[s] = True
        stack = [s]
        while stack and not seen[t]:
            u = stack.pop()
            for ei in net.g[u]:
                v = net.to[ei]
                if cap[ei] > 0 and not seen[v]:
                    seen[v] = True
                    parent[v] = ei
                    stack.append(v)
        if not seen[t]:
            break
        b, v = float("inf"), t
        while v != s:
            b = min(b, cap[parent[v]]); v = net.to[parent[v] ^ 1]
        v = t
        while v != s:
            cap[parent[v]] -= b; cap[parent[v] ^ 1] += b; v = net.to[parent[v] ^ 1]
        flow += b
        augment += 1
    return flow, augment, cap


def dinic(net, s, t, inf):
    """Dinic's: BFS membangun level graph, DFS mengirim blocking flow. Kembalikan (flow, fase_bfs, jumlah_path, residual)."""
    cap = net.cap[:]
    flow = phases = paths = 0
    while True:
        level = [-1] * net.n
        level[s] = 0
        q = deque([s])
        while q:
            u = q.popleft()
            for ei in net.g[u]:
                v = net.to[ei]
                if cap[ei] > 0 and level[v] < 0:
                    level[v] = level[u] + 1
                    q.append(v)
        if level[t] < 0:
            break
        phases += 1
        it = [0] * net.n

        def dfs(u, f):
            if u == t:
                return f
            while it[u] < len(net.g[u]):
                ei = net.g[u][it[u]]
                v = net.to[ei]
                if cap[ei] > 0 and level[v] == level[u] + 1:
                    d = dfs(v, min(f, cap[ei]))
                    if d > 0:
                        cap[ei] -= d; cap[ei ^ 1] += d
                        return d
                it[u] += 1
            return 0

        while True:
            f = dfs(s, inf)
            if f == 0:
                break
            flow += f
            paths += 1
    return flow, phases, paths, cap


def reachable_from(net, residual, s):
    """Himpunan vertex yang masih terjangkau dari s di graf residual (sisi S pada min-cut)."""
    seen = {s}
    q = deque([s])
    while q:
        u = q.popleft()
        for ei in net.g[u]:
            v = net.to[ei]
            if residual[ei] > 0 and v not in seen:
                seen.add(v); q.append(v)
    return seen
