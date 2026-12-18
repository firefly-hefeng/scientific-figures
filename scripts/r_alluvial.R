# One band for each observed complete path. No reconstruction from margins.
make_alluvial <- function(data, unit, card, opts) {
    stages <- names(data)[-1L]
    s <- length(stages)
    incomplete <- function(x) anyNA(x) || any(!nzchar(trimws(x)) | trimws(x) != x |
        tolower(x) %in% c("na", "n/a", "nan", "null", "none", ".", "?", "-"))
    if (!nrow(data) || !names(data)[1] %in% c("count", "id") || anyDuplicated(names(data)) ||
        s < 2L || s > 5L || incomplete(stages) || incomplete(unlist(data, use.names = FALSE))) {
        stop("Use count or id followed by 2-5 complete, uniquely named stages")
    }
    if (names(data)[1] == "id") {
        if (anyDuplicated(data[[1]])) stop("Duplicate object ID")
        weights <- rep(1, nrow(data))
    } else {
        if (any(!grepl("^[0-9]{1,6}$", data[[1]]))) stop("Invalid path frequency")
        weights <- as.numeric(data[[1]])
    }
    total <- sum(weights)
    if (min(weights) <= 0 || total > 999999) stop("Use positive frequencies, total <= 999999")

    total <- as.integer(total)
    values <- as.matrix(data[-1L])
    states <- unique(c(t(values)))
    k <- length(states)
    if (k < 2L || k > 4L) stop("Use 2-4 states")
    colors <- if (is.null(opts$colors)) {
        order_card <- if (length(card) >= 5L) c(2, 4, 5, 1) else seq_along(card)
        card[order_card[seq_len(k)]]
    } else opts$colors[states]
    if (anyNA(colors) || anyDuplicated(colors)) stop("Supply a different colour for every state")
    colors <- unname(colors)
    ribbons <- if (opts$strict) colors else vapply(colors, function(x) opts$tint(x, 60), "", USE.NAMES = FALSE)
    rgb <- grDevices::col2rgb(colors) / 255
    lum <- c(.2126, .7152, .0722) %*% ifelse(rgb <= .04045, rgb / 12.92, ((rgb + .055) / 1.055)^2.4)
    ink <- ifelse(c(lum) < sqrt(.0525) - .05, "#FFFFFF", "#000000")
    code <- toupper(substr(states, 1L, 1L))
    if (anyDuplicated(code) || any(!grepl("^[A-Z]$", code))) code <- LETTERS[seq_len(k)]

    # Integer keys preserve the first-seen state order without delimiter collisions.
    ids <- matrix(match(values, states), ncol = s)
    key <- drop((ids - 1) %*% k^((s - 1):0))
    paths <- ids[match(sort(unique(key)), key), , drop = FALSE]
    n <- as.integer(rowsum(weights, key))
    p <- nrow(paths)
    if (p < 2L) stop("A single unique trajectory is better shown in a table")
    frame <- data.frame(stage = rep(seq_len(s), each = p), state = as.vector(paths),
                        weight = n, path = seq_len(p))
    aes <- ggplot2::aes
    # Ask ggalluvial for complete-path lodes, then insert gaps without changing their heights.
    raw <- ggplot2::ggplot(frame, aes(x = stage, y = weight, stratum = state, alluvium = path)) +
        ggalluvial::geom_alluvium(reverse = TRUE, decreasing = NA, cement.alluvia = FALSE,
                                  aes.bind = "none", lode.guidance = "zigzag")
    lodes <- ggplot2::ggplot_build(raw)$data[[1L]]
    lodes$stratum <- as.integer(as.character(lodes$stratum))
    stopifnot(nrow(lodes) == s * p, all(lodes$ymax - lodes$ymin == n[lodes$alluvium]),
              all(lodes$stratum == paths[cbind(lodes$alluvium, lodes$x)]))
    nodes <- stats::aggregate(cbind(ymin, ymax) ~ x + stratum, lodes, range)
    nodes <- data.frame(x = nodes$x, state = as.integer(nodes$stratum),
                        low = nodes$ymin[, 1], high = nodes$ymax[, 2])
    nodes$count <- as.integer(nodes$high - nodes$low)
    stopifnot(all(tapply(nodes$count, nodes$x, sum) == total))

    # Work in millimetres on a single equal-scale canvas, including inter-state gaps.
    width <- if (is.null(opts$width)) 180 else opts$width
    text_mm <- function(x, pt = 8.5) systemfonts::string_width(
        x, family = opts$font, size = pt, res = 720, weight = "bold") * 25.4 / 720
    first <- match(seq_len(k), nodes$state[nodes$x == 1])
    left <- max(text_mm(c(stages, states, unit, paste0("n = ", total)), 8.6)) + 5 + anyNA(first) * 6
    body <- max(min(63, (width - left - 2) * .5), 4.7 * total / min(nodes$count), .60 * total / min(n))
    row <- 4.4
    gap <- 2.3
    base <- 2 + (s + 1) * row + 3
    top <- base + body + gap * (k - 1)
    height <- top + 8.5
    slot <- (width - left - 2) / p
    block <- max(12.5, max(text_mm(as.character(nodes$count), 9)) + max(text_mm(code)) + 4.8)
    inset <- max(block, text_mm(stages, 9.5)) / 2
    axes <- seq(left + inset, width - 2 - inset, length.out = s)
    if (body > 98) stop("A path or state is too small at this scale. Use a path table")
    if (min(diff(axes)) < max(21, block + 10, 2 * inset + 1) ||
        slot < max(text_mm(as.character(n), 8.2), text_mm(code, 8.2)) + 1.2)
        stop("Too dense at this width. Shorten labels, use a wider page or show a path table")
    to_y <- function(y, j) base + (k - j) * gap + y * body / total
    bands <- data.frame(x = axes[lodes$x], y = to_y(lodes$y, lodes$stratum),
        lo = to_y(lodes$ymin, lodes$stratum), hi = to_y(lodes$ymax, lodes$stratum),
        id = match(lodes$alluvium, order(-n)), tone = ribbons[paths[lodes$alluvium, 1]])
    fig <- ggplot2::ggplot(bands, aes(x = x, y = y, ymin = lo, ymax = hi, group = id,
                                      alluvium = id, fill = tone)) +
        ggalluvial::geom_alluvium(stat = "identity", width = block, alpha = 1,
              curve_type = "spline", knot.pos = .34, colour = "white", linewidth = .24) +
        ggplot2::scale_fill_identity() +
        ggplot2::coord_cartesian(xlim = c(0, width), ylim = c(0, height), expand = FALSE) +
        ggplot2::theme_void(base_family = opts$font) +
        ggplot2::theme(plot.margin = grid::unit(rep(0, 4), "mm"))

    labels <- character()
    text <- function(x, y, value, size = 8.6, colour = "black", align = .5, face = "bold") {
        labels <<- c(labels, as.character(value))
        fig <<- fig + ggplot2::annotate("text", x = x, y = y, label = as.character(value),
            family = opts$font, fontface = face, colour = colour, hjust = align, size = size,
            size.unit = "pt")
    }
    rect <- function(x, y, w, h, fill) {
        fig <<- fig + ggplot2::annotate("rect", xmin = x - w/2, xmax = x + w/2,
            ymin = y - h/2, ymax = y + h/2, fill = fill, colour = "white", linewidth = .24)
    }
    text(axes, top + 4.1, stages, 9.5)
    text(left - 2, top + 6.0, unit, 8.2, align = 1)
    text(left - 2, top + 1.75, paste0("n = ", total), 8.2, align = 1, face = "plain")
    x <- axes[nodes$x]
    y <- to_y((nodes$low + nodes$high) / 2, nodes$state)
    if (anyNA(first)) {
        # An independent key avoids attaching a late entry to a baseline node.
        key_y <- mean(c(top, base)) + (mean(seq_len(k)) - seq_len(k)) * 6
        text(left - 8.5, key_y, states, align = 1)
        rect(left - 5, key_y, 5, 5, colors)
        text(left - 5, key_y, code, 8.3, ink)
    } else {
        text(left - 2, y[nodes$x == 1][first], states, align = 1)
    }
    rect(x, y, block, nodes$count * body / total, colors[nodes$state])
    text(x - block/2 + 2.3, y, code[nodes$state], 8.3, ink[nodes$state])
    text(x + block/2 - 1.5, y, nodes$count, 9, ink[nodes$state], align = 1)

    tx <- left + slot * (seq_len(p) - .5)
    ty <- 2 + row * (s:1 + .5)
    text(left - 2, ty, stages, 8.2, align = 1, face = "plain")
    text(left - 2, 2 + row/2, "n", 8.2, align = 1)
    text(tx, 2 + row/2, n, 8.2)
    # Merge consecutive identical states along each trajectory.
    runs <- do.call(rbind, lapply(seq_len(p), function(i) {
        run <- rle(paths[i, ])
        data.frame(x = tx[i], y = ty[cumsum(run$lengths)] + (run$lengths - 1) * row / 2,
                   state = run$values, span = run$lengths)
    }))
    rect(runs$x, runs$y, slot - .2, runs$span * row, colors[runs$state])
    text(runs$x, runs$y, code[runs$state], 8.2, ink[runs$state])
    list(width = width, height = height, draw = function() print(fig), labels = labels,
         evidence = list(stages = stages, states = states, total = total, codes = code, colors = colors,
            paths = matrix(states[paths], ncol = s), frequencies = n, nodes = nodes,
            ribbon_colors = ribbons, paths_in_paint_order = order(-n),
            layout_mm = list(axes = axes, node_width = block, base = base, state_gap = gap,
                             height_per_unit = body / total, table_x = tx, table_y = ty, slot = slot, row = row),
            lodes = lodes[, c("alluvium", "x", "stratum", "ymin", "ymax")]))
}
