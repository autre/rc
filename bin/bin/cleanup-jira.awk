BEGIN {
    FPAT = "([^,]*)|(\"([^\"]|\"\")*\")"
    OFS = "\t"

    month["Jan"] = "01"; month["Feb"] = "02"; month["Mar"] = "03"; month["Apr"] = "04"
    month["May"] = "05"; month["Jun"] = "06"; month["Jul"] = "07"; month["Aug"] = "08"
    month["Sep"] = "09"; month["Oct"] = "10"; month["Nov"] = "11"; month["Dec"] = "12"
}

function unquote(s) {
    sub(/^"/, "", s)
    sub(/"$/, "", s)
    gsub(/""/, "\"", s)
    return s
}

function to_iso(ts,    parts, dmy, dparts, dd, mon, yy) {
    if (ts == "") {
        return ""
    }

    split(ts, parts, " ")
    dmy = parts[1]
    split(dmy, dparts, "/")

    dd = sprintf("%02d", dparts[1] + 0)
    mon = month[dparts[2]]
    yy = dparts[3] + 0

    return sprintf("20%02d-%s-%s", yy, mon, dd)
}

function to_int_part(v) {
    if (v == "") {
        return ""
    }

    if (v ~ /^-?[0-9]+\.[0-9]+$/) {
        sub(/\..*$/, "", v)
    }

    return v
}

NR == 1 {
    for (i = 1; i <= NF; i++) {
        header = unquote($i)

        if (i == 1) {
            sub(/^\xef\xbb\xbf/, "", header)
        }

        if (header == "Issue id" || header == "Assignee Id") {
            skip[i] = 1
            continue
        }

        if (header ~ /^Custom/) {
            if (match(header, /\(([^)]*)\)/, m)) {
                header = m[1]
            }
        }

        keep_count++
        keep_idx[keep_count] = i
        out_header[keep_count] = header
        header_name[i] = header
    }

    for (k = 1; k <= keep_count; k++) {
        printf "%s", out_header[k]
        if (k < keep_count) {
            printf OFS
        }
    }
    printf "\n"
    next
}

{
    for (k = 1; k <= keep_count; k++) {
        i = keep_idx[k]
        value = unquote($i)

        if (header_name[i] == "Created" || header_name[i] == "Updated") {
            value = to_iso(value)
        }

        if (header_name[i] == "Story Points" || header_name[i] == "Hours inprogress" || header_name[i] == "Hours qa" || header_name[i] == "Hours staging") {
            value = to_int_part(value)
        }

        printf "%s", value
        if (k < keep_count) {
            printf OFS
        }
    }
    printf "\n"
}