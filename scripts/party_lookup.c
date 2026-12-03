/* Keep the four shipped script selectors resolvable after name localization. */
typedef int (*Compare)(const char *, const char *);

typedef struct {
    union {
        char inline_bytes[16];
        const char *heap_bytes;
    } storage;
    unsigned int length;
    unsigned int capacity;
} GameString;

int match_party_member(const char *display, const char *selector, const char *image)
{
    Compare compare = *(Compare const *)(image + 0x261388);
    int original = compare(display, selector);
    if (original == 0)
        return 0;

    /* The constants are the existing script keys and one-based table 03 IDs. */
    unsigned int id;
    if (compare(selector, image + 0x2947f8) == 0)
        id = 67;  /* Coren */
    else if (compare(selector, image + 0x294a74) == 0)
        id = 49;  /* Fia */
    else if (compare(selector, image + 0x2947f0) == 0)
        id = 68;  /* Corra */
    else if (compare(selector, image + 0x294808) == 0)
        id = 74;  /* Zannon */
    else
        return original;

    const char *manager = *(const char *const *)(image + 0x2f2a2c);
    if (!manager || *(const unsigned int *)(manager + 0x106c) < 3)
        return original;
    const unsigned int *counts = *(const unsigned int *const *)(manager + 0x1070);
    const char *tables = *(const char *const *)(manager + 0x1074);
    if (!counts || !tables || counts[2] < id)
        return original;
    const GameString *names = *(const GameString *const *)(tables + 2 * 12);
    if (!names || !names[id - 1].length)
        return original;

    const GameString *name = &names[id - 1];
    const char *localized = name->capacity < 16 ? name->storage.inline_bytes : name->storage.heap_bytes;
    return compare(display, localized) == 0 ? 0 : original;
}
