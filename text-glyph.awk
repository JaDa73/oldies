BEGIN {
    glyphs = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    glyphs = glyphs "abcdefghijklmnopqrstuvwxyz"
    glyphs = glyphs "1234567890"
    glyphs = glyphs "?.,!/() "

    for (i = 1; i <= length(glyphs); i++)
        map[substr(glyphs, i, 1)] = i - 1

    undef = map["?"]
}
{
    gsub(/\r/, "")

    if (NR > 1)
        printf "%c", map[" "]

    for (i = 1; i <= length($$0); i++) {
        c = substr($$0, i, 1)
        printf "%c", (c in map ? map[c] : undef)
    }
}
END {
    printf "%c", 255
}
endef