import csv
import operator


def get_csv_data(fd):
    # CSV parser as generator
    yield from csv.DictReader(fd)


def pivot_timeserie(fd, index, key, value, output):
    # Simple pivot table implementation.
    # Beware, input data *MUST* be ordered by index value.
    fd.seek(0)
    keys = {}
    p = 1
    # We need to get the keys first
    for r in get_csv_data(fd):
        if r[key] not in keys:
            keys[r[key]] = p
            p += 1
    sk = sorted(list(keys.items()), key=operator.itemgetter(1))
    # CSV Header
    line = [index] + [x[0] for x in sk]
    p_index = ""
    fd.seek(0)
    # Write the last line
    output.write(",".join(line) + "\n")
