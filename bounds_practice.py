LO, HI, STEP = 600, 2000, 100     # every amount is a multiple of 100 between 600 and 2000


def feasible_range(total, n):
    """Range of ONE person's amount, knowing only: n people sum to `total`,
    and every amount lies in [LO, HI]."""
    low = max(LO, total - (n - 1) * HI)    # the others claimed as much as possible
    high = min(HI, total - (n - 1) * LO)   # the others claimed as little as possible
    return low, high


print(feasible_range(8000, 6))   # a normal total
print(feasible_range(3600, 6))   # the smallest possible total for 6 people
print(feasible_range(4000, 6))   # a small total
print(feasible_range(12000, 6))  # the largest possible total for 6 people