# Each observed, non-empty membership pattern gets exactly one column.
make_upset <- function(data, unit, card, opts) {
  if (ncol(data) < 4 || ncol(data) > 7) stop("Supply id followed by 3-6 sets")
  sets <- names(data)[-1]
  fields <- c(names(data), data[[1]], unit)
  if (names(data)[1] != "id" || !nrow(data) || length(unit) != 1 ||
      anyDuplicated(names(data)) || anyDuplicated(data[[1]]) ||
      anyNA(fields) || any(!nzchar(fields) | trimws(fields) != fields |
                           grepl("[[:cntrl:]]", fields)))
    stop("Supply id and 3-6 named binary sets, unique IDs and a count unit")
  bits <- as.matrix(data[-1])
  if (any(!bits %in% c("0", "1"))) stop("Use literal 0 or 1. Do not impute missing memberships")
  storage.mode(bits) <- "integer"
  rownames(bits) <- data[[1]]
  degree <- rowSums(bits)
  keep <- degree > 0
  if (!any(keep)) stop("No members in the union")
  m <- ComplexHeatmap::make_comb_mat(bits[keep, , drop = FALSE], mode = "distinct")
  masks <- ComplexHeatmap::comb_name(m)
  sizes <- unname(ComplexHeatmap::comb_size(m))
  k <- unname(ComplexHeatmap::comb_degree(m))
  set_sizes <- unname(ComplexHeatmap::set_size(m))
  patterns <- apply(bits, 1, paste0, collapse = "")
  stopifnot(identical(ComplexHeatmap::set_name(m), sets),
            all(set_sizes == colSums(bits)), sum(sizes) == sum(keep),
            all(sizes == tabulate(match(patterns[keep], masks), nbins = length(masks))))
  ord <- order(k, -sizes, masks)
  levels <- sort(unique(k))
  singles <- colSums(bits[degree == 1, , drop = FALSE])
  totals <- cbind(single = singles, shared = set_sizes - singles)
  overview <- c(unit, "Union", "One set", "Shared", "None")
  amounts <- c(nrow(bits), sum(keep), sum(degree == 1), sum(degree > 1), sum(!keep))
  inks <- unname(figure_colours(opts, c("single", "shared")))
  colours <- ifelse(k == 1, inks[1], inks[2])
  groups <- paste(levels, ifelse(levels == 1, "set", "sets"))
  ticks <- pretty(c(0, max(sizes)), 3)
  ticks <- unique(as.integer(ticks[ticks >= 0 & ticks <= max(sizes)]))
  measure <- function(s, size = 8.9, weight = "bold")
    max(systemfonts::string_width(as.character(s), family = opts$font, size = size,
                                  weight = weight, res = 720)) * 25.4 / 720
  if (measure(sets, 8.8, "normal") > 18 || measure(unit, 9.1) > 38 ||
      measure(set_sizes, 8.7) > 8 || nrow(data) > 99999)
    stop("Shorten labels or redesign the set-total column")
  spacer <- max(10, 6.5 + measure(ticks, 8.4, "normal"))
  width <- opts$width
  if (is.null(width)) width <- min(180, max(104, 70 + 8 * length(k) + 2.5 * (length(levels) - 1)))
  # Set names, totals and the tick gutter are fixed in mm. Test each degree
  # header against its neighbour even when a slice has only one combination.
  pitch <- (width - 58 - spacer - 2.5 * (length(levels) - 1)) / length(k)
  spans <- as.numeric(table(k)) * pitch
  if (!is.finite(width) || width > 180 || pitch < max(5.6, measure(sizes, 8.6, "normal") + 1) ||
      any(head(spans, -1) + tail(spans, -1) + 5 < 2 * (measure(groups, 8.6) + .5)))
    stop("Exact counts do not fit. Use a wider layout or split panels without dropping patterns")
  height <- 42 + 6.25 * length(sets)
  mm <- function(x) grid::unit(x, "mm")
  font <- function(size, face = "plain") grid::gpar(fontfamily = opts$font, fontsize = size, fontface = face)
  draw <- function() {
    top <- ComplexHeatmap::HeatmapAnnotation(
      Degree = ComplexHeatmap::anno_block(height = mm(5.5), labels = groups,
        labels_gp = font(8.6, "bold"), gp = grid::gpar(fill = NA, col = NA)),
      Exact = ComplexHeatmap::anno_barplot(sizes, height = mm(27), bar_width = min(.72, 10 / pitch),
        gp = grid::gpar(fill = colours, col = "black", lwd = .7),
        border = FALSE, extend = 0, axis = FALSE, ylim = c(0, max(sizes))),
      gap = mm(6.8), show_annotation_name = FALSE)
    side <- ComplexHeatmap::rowAnnotation(
      Set = ComplexHeatmap::anno_text(sets, gp = font(8.8), width = mm(18),
                                     just = "left", location = mm(0)),
      Members = ComplexHeatmap::anno_barplot(totals, width = mm(22), axis = FALSE,
        border = FALSE, bar_width = .65, extend = 0,
        gp = grid::gpar(fill = inks, col = "black", lwd = .7)),
      Total = ComplexHeatmap::anno_text(set_sizes, gp = font(8.7, "bold"), width = mm(8),
                                       just = "right", location = mm(8)),
      Spacer = ComplexHeatmap::anno_empty(width = mm(spacer), border = FALSE),
      gap = mm(1.4), show_annotation_name = FALSE)
    ht <- ComplexHeatmap::UpSet(m, comb_col = "black", pt_size = mm(3.8), lwd = 1.4,
      name = "Membership", bg_col = "#FFFFFF", bg_pt_col = "#FFFFFF",
      set_order = seq_along(sets), comb_order = ord,
      top_annotation = top, left_annotation = side, right_annotation = NULL,
      show_row_names = FALSE, show_column_names = FALSE, column_title = NULL,
      column_split = factor(k, levels = levels), column_gap = mm(2.5), use_raster = FALSE)
    out <- ComplexHeatmap::draw(ht, padding = mm(c(1.2, 1.6, 1.2, 3.0)))
    stopifnot(all(unlist(ComplexHeatmap::column_order(out)) == ord))
    for (i in seq_along(levels)) {
      sub <- ord[k[ord] == levels[i]]
      ComplexHeatmap::decorate_heatmap_body("Membership", {
        # UpSet uses one ink for dots and joins. Cover only active dots with
        # outlined source fills, keeping joins black even for near-white inks.
        active <- unclass(m)[, sub, drop = FALSE]
        ix <- which(active == 1, arr.ind = TRUE)
        grid::grid.points((ix[, 2] - .5) / length(sub), 1 - (ix[, 1] - .5) / length(sets),
                          pch = 21, size = mm(3.8),
                          gp = grid::gpar(fill = colours[sub[ix[, 2]]], col = "black", lwd = .7))
        # Leave the connecting line unobstructed when it spans inactive sets.
        outside <- apply(active, 2, function(bits) {
          members <- which(bits == 1)
          seq_along(bits) < min(members) | seq_along(bits) > max(members)
        })
        ix <- which(outside, arr.ind = TRUE)
        if (nrow(ix)) {
          grid::grid.points((ix[, 2] - .5) / length(sub), 1 - (ix[, 1] - .5) / length(sets),
                            pch = 16, size = mm(.75), gp = grid::gpar(col = "black"))
        }
      }, column_slice = i)
      ComplexHeatmap::decorate_annotation("Exact", {
        grid::grid.text(sizes[sub], (seq_along(sub) - .5) / length(sub),
          grid::unit(sizes[sub] / max(sizes), "npc") + mm(2), gp = font(8.6))
        grid::grid.lines(c(0, 1), c(0, 0), gp = grid::gpar(lwd = .75))
        grid::grid.lines(c(0, 1), grid::unit(c(1, 1), "npc") + mm(5), gp = grid::gpar(lwd = .75))
        if (i == 1) {
          grid::grid.lines(c(0, 0), c(0, 1), gp = grid::gpar(lwd = .75))
          grid::grid.segments(mm(-1), ticks / max(sizes), mm(0), ticks / max(sizes), gp = grid::gpar(lwd = .75))
          grid::grid.text(ticks, mm(-1.7), ticks / max(sizes), just = "right", gp = font(8.4))
          grid::grid.text("Exact (n)", mm(1.5 - spacer), .5, rot = 90, gp = font(9))
        }
      }, slice = i)
    }
    ComplexHeatmap::decorate_annotation("Set", {
      top_y <- grid::unit(1, "npc")
      y <- top_y + mm(c(37, 29.5, 23.5, 17.5, 11.5))
      grid::grid.text(overview, x = mm(c(0, 0, 6, 6, 0)), y = y, just = "left",
                      gp = font(9.1, c("bold", "plain", "plain", "plain", "plain")))
      grid::grid.text(amounts[1], x = mm(50.8), y = y[1], just = "right", gp = font(9.4, "bold"))
      grid::grid.text(amounts[-1], x = mm(50.8), y = y[-1], just = "right", gp = font(9, "bold"))
      grid::grid.rect(mm(2), y[3:4], mm(4), mm(2.8),
                      gp = grid::gpar(fill = inks, col = "black", lwd = .7))
      grid::grid.text("Set", mm(0), top_y + mm(4), just = "left", gp = font(8.9, "bold"))
      grid::grid.text("Total", mm(50.8), top_y + mm(4), just = "right", gp = font(8.9, "bold"))
      grid::grid.segments(mm(0), top_y + mm(c(33, 1)), mm(50.8), top_y + mm(c(33, 1)),
                          gp = grid::gpar(lwd = .75))
    })
  }
  list(width = width, height = height, draw = draw,
       labels = c(sets, set_sizes, overview, amounts, groups, sizes, ticks, "Set", "Total", "Exact (n)"),
       evidence = list(mode = "distinct", total = nrow(data), union = sum(keep),
         single = sum(degree == 1), shared = sum(degree > 1), excluded_zero_ids = data[[1]][!keep],
         sets = data.frame(set = sets, total = set_sizes, totals),
         intersections = data.frame(mask = masks[ord], degree = k[ord], n = sizes[ord],
                                    fill = colours[ord])))
}
