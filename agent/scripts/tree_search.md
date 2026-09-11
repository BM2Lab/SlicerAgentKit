# Count-aware ontology expand (`tree_search.py`)

Resolve a query term to a vocabulary-tree node, then decide which canonical concepts to
emit by comparing each node’s training count to the **effective coverage** of its
subtree (bottom-up). Pathology nodes are skipped; shared labels are deduplicated.

Implementation: `agent/scripts/tree_search.py` (`expand`, `search`).

---

## Pseudocode (general)

**Input:** ontology tree \(T\); each node \(v\) has training count \(c(v)\) and children
\(\mathrm{Ch}(v)\) (non-pathology only). Query term \(q\).

**Output:** set of concept labels \(\mathrm{Emit}(v^\star)\) for the matched node \(v^\star\).

For every node \(v\) compute a triple \((\mathrm{cover}(v),\, \mathrm{emit}(v),\, \mathrm{dec}(v))\)
in **post-order** (children before parents):

1. If \(v\) is pathology: \(\mathrm{cover}(v)=0\), \(\mathrm{emit}(v)=\emptyset\), stop.
2. Let \(K = \mathrm{Ch}(v)\) (unique non-pathology children).
3. If \(K = \emptyset\) (leaf):
   - \(\mathrm{dec}(v) \leftarrow \textbf{keep}\)
   - \(\mathrm{cover}(v) \leftarrow c(v)\)
   - \(\mathrm{emit}(v) \leftarrow \{v\}\)
4. Otherwise, first resolve every child \(u \in K\) (recursive / memoized).
   - \(\displaystyle S \leftarrow \sum_{u \in K} \mathrm{cover}(u)\)
   - If \(S > c(v)\):
     - \(\mathrm{dec}(v) \leftarrow \textbf{expand}\)
     - \(\mathrm{cover}(v) \leftarrow S\)
     - \(\displaystyle \mathrm{emit}(v) \leftarrow \bigoplus_{u \in K} \mathrm{emit}(u)\)
       (concatenate / union of child emit sets; dedupe labels)
   - Else:
     - \(\mathrm{dec}(v) \leftarrow \textbf{keep}\)
     - \(\mathrm{cover}(v) \leftarrow c(v)\)
     - \(\mathrm{emit}(v) \leftarrow \{v\}\)
       (child emit sets are **not** returned; they only informed \(S\))

**Query:** match \(q\) to \(v^\star\) (exact label or synonym). Return \(\mathrm{emit}(v^\star)\).

**Complexity:** one post-order pass over the relevant subtree, \(O(|V_{\mathrm{sub}}| + |E_{\mathrm{sub}}|)\), with memoization so shared children are solved once.

**Note:** \(\mathrm{cover}(u) \ge c(u)\) always. Deep undercounting raises a child’s cover above its own \(c(u)\), which can change an ancestor’s keep/expand decision—unlike comparing only \(\sum c(u)\) at the next level.

---

## Pseudocode (LaTeX / paper)

Paste into a paper that already loads `algorithm` + `algpseudocode` (not the older `algorithmic` package):

```latex
\usepackage{algorithm}
\usepackage{algpseudocode}

\begin{algorithm}[t]
\caption{Bottom-up count-aware concept expand}
\label{alg:tree-expand}
\begin{algorithmic}[1]
\Require Ontology tree $T$; node counts $c(v)$; non-pathology children $\mathrm{Ch}(v)$; query $q$
\Ensure Concept set $\mathrm{Emit}(v^\star)$ for the node $v^\star$ matched by $q$
\Statex
\Function{Decide}{$v$}
  \If{$v$ is pathology}
    \State $\mathrm{cover}(v) \gets 0$;\ $\mathrm{emit}(v) \gets \emptyset$
    \State \Return
  \EndIf
  \State $K \gets \mathrm{Ch}(v)$ \Comment{unique non-pathology children}
  \If{$K = \emptyset$}
    \State $\mathrm{dec}(v) \gets \textsc{Keep}$;\ $\mathrm{cover}(v) \gets c(v)$;\ $\mathrm{emit}(v) \gets \{v\}$
    \State \Return
  \EndIf
  \ForAll{$u \in K$}
    \State \Call{Decide}{$u$} \Comment{post-order: children first}
  \EndFor
  \State $S \gets \sum_{u \in K} \mathrm{cover}(u)$
  \If{$S > c(v)$}
    \State $\mathrm{dec}(v) \gets \textsc{Expand}$;\ $\mathrm{cover}(v) \gets S$
    \State $\mathrm{emit}(v) \gets \bigcup_{u \in K} \mathrm{emit}(u)$ \Comment{deduplicated}
  \Else
    \State $\mathrm{dec}(v) \gets \textsc{Keep}$;\ $\mathrm{cover}(v) \gets c(v)$;\ $\mathrm{emit}(v) \gets \{v\}$
  \EndIf
\EndFunction
\Statex
\State $v^\star \gets \mathrm{Match}(q, T)$ \Comment{exact label or synonym}
\State \Call{Decide}{$v^\star$}
\State \Return $\mathrm{emit}(v^\star)$
\end{algorithmic}
\end{algorithm}
```

Inline math form of the decision (for text):

```latex
\[
\mathrm{cover}(v)=
\begin{cases}
c(v) & \text{if }v\text{ is a leaf or }S(v)\le c(v),\\[4pt]
S(v) & \text{if }S(v)>c(v),
\end{cases}
\qquad
S(v)=\sum_{u\in\mathrm{Ch}(v)}\mathrm{cover}(u),
\]
\[
\mathrm{emit}(v)=
\begin{cases}
\{v\} & \text{if }\mathrm{dec}(v)=\textsc{Keep},\\[4pt]
\displaystyle\bigcup_{u\in\mathrm{Ch}(v)}\mathrm{emit}(u)
  & \text{if }\mathrm{dec}(v)=\textsc{Expand}.
\end{cases}
\]
```
