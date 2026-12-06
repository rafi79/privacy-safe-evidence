from sympy import Matrix, zeros


def identified(A, n):
    """Which of the n people have an exactly computable amount?"""
    if A.rows == 0:
        return set()
    r = A.rank()
    found = set()
    for j in range(n):
        e = zeros(1, n)
        e[0, j] = 1                       # a row that picks out person j only
        if A.col_join(e).rank() == r:     # adding it teaches us nothing new
            found.add(j)                  # so person j is already determined
    return found


A = Matrix([[1, 1, 1, 1, 1, 1]])          # total of 6 people
B = A.col_join(Matrix([[1, 1, 1, 1, 1, 0]]))   # plus total without the 6th
print(identified(A, 6))                   # expected: set()
print(identified(B, 6))                   # expected: {5}  (the 6th person)