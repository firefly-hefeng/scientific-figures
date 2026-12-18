# Double dendrogram with incomplete profiles kept in a separate, unclustered block.
make_heatmap <- function(data, unit, card, opts) {
    ids <- data[[1]]
    sites <- names(data)[-1]
    fields <- c(names(data), ids, unit)
    if (nrow(data) < 3 || nrow(data) > 30 || length(sites) < 2 || length(sites) > 8 ||
        anyDuplicated(ids) || anyDuplicated(names(data)) || anyNA(fields) ||
        any(!nzchar(fields) | trimws(fields) != fields | grepl("[[:cntrl:]]", fields)))
        stop("Use 3-30 unique rows and 2-8 named numeric columns with short labels")
    raw <- as.matrix(data[-1])
    if (anyNA(raw) || any(!grepl("^$|^[+-]?([0-9]{1,4}([.][0-9]{1,3})?|[.][0-9]{1,3})$", raw)))
        stop("Use decimals (up to four integral and three fractional digits) or blank cells")
    x <- matrix(as.numeric(raw), nrow(data), dimnames = list(ids, sites))
    x[x == 0] <- 0  # Avoid printing a negative sign on a zero imported as "-0".
    observed <- rowSums(!is.na(x))
    full <- which(complete.cases(x))
    partial <- which(!complete.cases(x))
    if (any(observed == 0) || length(full) < 3)
        stop("Need at least three complete profiles and no empty rows")
    tree <- function(m) {
        d <- stats::dist(m)
        if (max(d) == 0) stop("No variation for one or both trees")
        stats::hclust(d, method = "average")
    }
    rows <- tree(x[full, ])
    cols <- tree(t(x[full, ]))
    order <- c(full[rows$order], partial)
    positive <- rowSums(x > 0, na.rm = TRUE)
    fraction <- paste0(positive, "/", observed)

    # Keep boundaries in integer thousandths to avoid moving exact ties across bins.
    peak <- round(max(abs(x), na.rm = TRUE) * 1000)
    if (tolower(unit) == "pearson r" && peak > 1000) stop("Pearson r must be in [-1, 1]")
    step <- opts$step
    if (is.null(step)) {
        steps <- as.vector(outer(c(1:6, 8), 10^(0:6)))
        step <- min(steps[3 * steps >= peak]) / 1000
    }
    if (!is.finite(step) || step <= 0 || step != round(step, 3) || peak > 3 * round(step * 1000))
        stop("Use a positive step of at most three decimals covering the data within +/-3 steps")
    garnet <- opts$palette == "Garnet"
    if (garnet) {
        if (opts$strict) stop("Garnet needs tints for six bins. Use Porcelain with strict colours")
        blue <- card[5]
        red <- card[1]
        inks <- c(blue, opts$tint(blue, 60), opts$tint(blue, 25),
                  opts$tint(red, 25), opts$tint(red, 60), red)
    } else if (opts$palette == "Porcelain") {
        inks <- rev(card)
    } else stop("Use Garnet or Porcelain for a signed matrix")
    bins <- sign(x) * ceiling(round(abs(x) * 1000) / round(step * 1000))
    colours <- setNames(append(inks, "#FFFFFF", after = 3), -3:3)
    digits <- max(nchar(sub("^[^.]*[.]?", "", raw)))
    fmt <- function(v, places) sub("^-", "\u2212", formatC(v, format = "f", digits = places))
    cells <- matrix(fmt(x, digits), nrow(x))
    cells[is.na(x)] <- "\u00d7"
    step_digits <- nchar(sub("0+$", "", sub(".*[.]", "", sprintf("%.3f", step))))
    ticks <- fmt((-3:3) * step, step_digits)
    labels <- c(names(data), ids, cells, "Positive", fraction, unit, ticks)
    if (length(partial)) labels <- c(labels, "Partial", "\u00d7 Missing")
    mm <- function(v) grid::unit(v, "mm")
    gp <- function(size = 8.6, ...) grid::gpar(fontfamily = opts$font, fontsize = size, ...)
    heading <- gp(9.1, fontface = "bold")
    measure <- function(s, size = 8.6, weight = "normal") {
        max(systemfonts::string_width(s, family = opts$font, size = size, weight = weight, res = 720)) * 25.4 / 720
    }
    key <- max(measure(ids), measure(names(data)[1], 9.1, "bold")) + .7
    title <- measure(unit, 9.1, "bold")
    missing <- if (length(partial)) measure("\u00d7 Missing") else 0
    span <- max(7.4, measure(ticks, 8.2) + 1) * 6
    width <- if (is.null(opts$width)) max(89, key + 40 + length(sites) * 12, title + span + missing + 12) else opts$width
    track <- if (width < 105) 10 else 16
    left <- if (width < 105) 10 else 12
    pitch <- (width - left - key - track - 13.5) / length(sites)
    if (pitch < measure(cells, 8.2) + 1 || width < title + span + missing + 12 ||
        width > 180 || measure(sites) > 18) stop("Use a wider layout up to 180 mm or shorten labels")
    angle <- measure(sites) + 1 > pitch
    bottom <- if (angle) 14 + measure(sites) * .82 else 17
    height <- bottom + 12 + 4.8 * nrow(data) + as.integer(length(partial) > 0)
    share <- positive / observed
    tracks <- cbind(share, 1 - share)
    bar_gp <- grid::gpar(fill = c(inks[6], "#FFFFFF"), col = "#000000", lwd = .7)
    draw <- function() {
        block <- function(ix, complete) {
            values <- matrix(as.character(bins[ix, ]), length(ix), dimnames = list(ids[ix], sites))
            sidebars <- ComplexHeatmap::rowAnnotation(
                ID = ComplexHeatmap::anno_text(ids[ix], width = mm(key), gp = gp()),
                share = ComplexHeatmap::anno_barplot(tracks[ix, , drop = FALSE], width = mm(track),
                    ylim = c(0, 1), extend = 0, baseline = 0, bar_width = .56, border = FALSE,
                    axis = FALSE, gp = bar_gp),
                count = ComplexHeatmap::anno_text(fraction[ix], width = mm(6), gp = gp()),
                gap = mm(1), show_annotation_name = FALSE)
            ComplexHeatmap::Heatmap(values, name = if (complete) "profiles" else "partial",
                col = colours, na_col = "#FFFFFF", use_raster = FALSE,
                show_heatmap_legend = FALSE, show_row_names = FALSE,
                show_column_names = FALSE, right_annotation = sidebars,
                cluster_rows = if (complete) rows else FALSE, row_dend_width = mm(left),
                cluster_columns = if (complete) cols else FALSE, column_dend_height = mm(9),
                row_dend_reorder = FALSE, column_dend_reorder = FALSE,
                row_dend_gp = grid::gpar(lwd = .76), column_dend_gp = grid::gpar(lwd = .76),
                rect_gp = grid::gpar(col = "#FFFFFF", lwd = .75),
                cell_fun = function(j, i, xx, yy, w, h, fill) {
                    reverse <- garnet && isTRUE(abs(bins[ix[i], j]) == 3)
                    grid::grid.text(cells[ix[i], j], xx, yy, gp = gp(8.2, col = if (reverse) "white" else "black"))
                })
        }
        ht <- block(full, TRUE)
        if (length(partial)) ht <- ComplexHeatmap::`%v%`(ht, block(partial, FALSE))
        ht <- ComplexHeatmap::draw(ht, padding = mm(c(bottom, 2, 2, 2)), ht_gap = mm(1))
        stopifnot(identical(unname(ComplexHeatmap::column_order(ht, name = "profiles")), cols$order),
                  identical(unname(ComplexHeatmap::row_order(ht, name = "profiles")), rows$order))
        ComplexHeatmap::decorate_heatmap_body("profiles", {
            grid::grid.text(names(data)[1], grid::unit(1, "npc") + mm(1), grid::unit(1, "npc") + mm(3),
                            just = "left", gp = heading)
            grid::grid.text("Positive", grid::unit(1, "npc") + mm(key + 5 + track / 2),
                            grid::unit(1, "npc") + mm(3), gp = heading)
        })
        if (length(partial)) ComplexHeatmap::decorate_heatmap_body("partial", {
            grid::grid.text("Partial", mm(-1), .5, just = "right", gp = gp())
        })
        ComplexHeatmap::decorate_heatmap_body(if (length(partial)) "partial" else "profiles", {
            grid::grid.text(sites[cols$order], (seq_along(sites) - .5) / length(sites),
                            mm(if (angle) -1.7 else -2.6), rot = if (angle) 55 else 0,
                            just = if (angle) "right" else "centre", gp = gp())
        })
        origin <- (width - span + title - missing) / 2
        grid::grid.text(unit, mm(origin - 4), mm(7), just = "right", gp = heading)
        grid::grid.rect(mm(origin + (1:6 - .5) * span / 6), mm(7), mm(span / 6), mm(3),
                        gp = grid::gpar(fill = inks, col = NA))
        grid::grid.text(ticks, mm(origin + 0:6 * span / 6), mm(3), gp = gp(8.2))
        if (length(partial)) grid::grid.text("\u00d7 Missing", mm(origin + span + 4), mm(7),
                                              just = "left", gp = gp())
    }
    summary_tree <- function(h) list(order = h$labels[h$order], merge = h$merge, heights = h$height)
    list(width = width, height = height, labels = labels, draw = draw,
         evidence = list(row_order = ids[order], column_order = sites[cols$order], partial = ids[partial],
                         complete = ids[full], distance = "Euclidean", linkage = "average",
                         row_tree = summary_tree(rows), column_tree = summary_tree(cols),
                         values = x[order, cols$order], bins = bins[order, cols$order], step = step,
                         positive = positive[order], observed = observed[order], inks = inks))
}
