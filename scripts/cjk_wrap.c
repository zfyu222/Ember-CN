/* Wrap the caption using the game's actual glyph measurements. This file is
   compiled freestanding for the Steam x86 executable. */
#if defined(__i386__)
#define THISCALL __attribute__((thiscall))
#else
#define THISCALL
#endif

typedef unsigned int Rune;
typedef int (THISCALL *Measure)(void *widget, const char *text);
typedef char *(*Allocate)(unsigned int bytes);

static Rune read_rune(const char **cursor)
{
    const unsigned char *text = (const unsigned char *)*cursor;
    Rune rune = *text++;
    unsigned int left = 0;
    if (rune >= 0xf0) {
        rune &= 7;
        left = 3;
    } else if (rune >= 0xe0) {
        rune &= 15;
        left = 2;
    } else if (rune >= 0xc0) {
        rune &= 31;
        left = 1;
    }
    while (left--) {
        if ((*text & 0xc0) != 0x80) {
            *cursor = (const char *)text;
            return 0xfffd;
        }
        rune = (rune << 6) | (*text++ & 63);
    }
    *cursor = (const char *)text;
    return rune;
}

static int east_asian(Rune rune)
{
    return (rune >= 0x2e80 && rune <= 0xa4cf) ||
           (rune >= 0xac00 && rune <= 0xd7a3) ||
           (rune >= 0xf900 && rune <= 0xfaff) ||
           (rune >= 0xff01 && rune <= 0xff60) ||
           (rune >= 0x20000 && rune <= 0x323af);
}

static int opening(Rune rune)
{
    return rune == '(' || rune == '[' || rune == '{' || rune == '<' ||
           rune == 0x2018 || rune == 0x201c || rune == 0xff08 ||
           rune == 0xff3b || rune == 0xff5b ||
           (rune >= 0x3008 && rune <= 0x3014 && (rune & 1) == 0);
}

static int closing(Rune rune)
{
    return rune == ')' || rune == ']' || rune == '}' || rune == '>' ||
           rune == ',' || rune == '.' || rune == ':' || rune == ';' ||
           rune == '!' || rune == '?' || rune == 0x2019 || rune == 0x201d ||
           rune == 0x2026 || rune == 0x3001 || rune == 0x3002 ||
           rune == 0xff09 || rune == 0xff0c || rune == 0xff1a ||
           rune == 0xff1b || rune == 0xff01 || rune == 0xff1f ||
           rune == 0xff3d || rune == 0xff5d ||
           (rune >= 0x3009 && rune <= 0x3015 && (rune & 1) == 1);
}

static int newline(Rune rune)
{
    return rune == '\n' || rune == '\r' || rune == 0;
}

static int width(char *start, char *end, void *widget, Measure measure)
{
    char following = *end;
    *end = 0;
    int answer = measure(widget, start);
    *end = following;
    return answer;
}

char *wrap_cjk(char *input, void *widget, int limit, Measure measure, Allocate allocate)
{
    const char *scan = input;
    int compatible = 0;
    while (*scan) {
        compatible |= east_asian(read_rune(&scan));
    }
    unsigned int size = (unsigned int)(scan - input);
    if (!compatible || limit <= 0 || size > 0x3fffffff)
        return 0;

    char *result = allocate(size * 2 + 1);
    if (!result)
        return 0;
    char *dest = result;
    while (*input) {
        if (*input == '\r' || *input == '\n') {
            *dest++ = *input++;
            continue;
        }

        const char *current = input;
        char *end = input;
        char *line_end = 0;
        char *next_line = 0;
        Rune previous = 0;
        for (;;) {
            const char *next = current;
            Rune rune = read_rune(&next);
            if (newline(rune))
                break;
            if (current != input && !opening(previous) && !closing(rune)) {
                if (rune == ' ') {
                    line_end = (char *)current;
                    next_line = (char *)next;
                } else if (previous != ' ' && (east_asian(previous) || east_asian(rune))) {
                    line_end = (char *)current;
                    next_line = (char *)current;
                }
            }
            if (width(input, (char *)next, widget, measure) > limit) {
                if (end == input)
                    end = (char *)next;
                if (!line_end) {
                    line_end = end;
                    next_line = end;
                }
                break;
            }
            end = (char *)next;
            previous = rune;
            current = next;
        }

        int wrapped = !newline((unsigned char)*current);
        char *stop = wrapped ? line_end : end;
        while (input < stop)
            *dest++ = *input++;
        if (wrapped) {
            input = next_line;
            if (!newline((unsigned char)*input))
                *dest++ = '\n';
        }
    }
    *dest = 0;
    return result;
}
