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

static const char *string_bytes(const GameString *text)
{
    return text->capacity < 16 ? text->storage.inline_bytes : text->storage.heap_bytes;
}

static int different(const char *left, const char *right)
{
    while (*left && *left == *right) {
        ++left;
        ++right;
    }
    return *left != *right;
}

static int selector_matches(const char *left, const char *right, Compare compare)
{
    return (compare ? compare(left, right) : different(left, right)) == 0;
}

static const char *localized_party_name(const char *selector, const char *image, Compare compare)
{
    /* The constants are the existing script keys and one-based table 03 IDs. */
    unsigned int id;
    if (selector_matches(selector, image + 0x2947f8, compare))
        id = 67;  /* Coren */
    else if (selector_matches(selector, image + 0x294a74, compare))
        id = 49;  /* Fia */
    else if (selector_matches(selector, image + 0x2947f0, compare))
        id = 68;  /* Corra */
    else if (selector_matches(selector, image + 0x294808, compare))
        id = 74;  /* Zannon */
    else
        return 0;

    const char *manager = *(const char *const *)(image + 0x2f2a2c);
    if (!manager || *(const unsigned int *)(manager + 0x106c) < 3)
        return 0;
    const unsigned int *counts = *(const unsigned int *const *)(manager + 0x1070);
    const char *tables = *(const char *const *)(manager + 0x1074);
    if (!counts || !tables || counts[2] < id)
        return 0;
    const GameString *names = *(const GameString *const *)(tables + 2 * 12);
    if (!names || !names[id - 1].length)
        return 0;

    return string_bytes(&names[id - 1]);
}

int match_party_member(const char *display, const char *selector, const char *image)
{
    Compare compare = *(Compare const *)(image + 0x261388);
    int original = compare(display, selector);
    if (original == 0)
        return 0;
    const char *localized = localized_party_name(selector, image, compare);
    return localized && compare(display, localized) == 0 ? 0 : original;
}

int match_exact_party_member(const GameString *display, const char *selector, const char *image)
{
    const char *text = string_bytes(display);
    if (!different(text, selector))
        return 1;
    const char *localized = localized_party_name(selector, image, 0);
    return localized && !different(text, localized);
}
