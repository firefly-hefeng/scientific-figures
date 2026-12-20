# Both readers use independent observations in first-seen group order.
distribution_rows <- function(data, card, opts) {
  if (!identical(names(data), c("id", "group", "value")) || !nrow(data) || anyNA(data) ||
      anyDuplicated(data$id) || any(!nzchar(data$id) | !nzchar(data$group)) ||
      any(vapply(data, function(x) any(trimws(x) != x | grepl("[[:cntrl:]]", x)), logical(1))))
    stop("Use id,group,value with unique non-empty IDs and complete, trimmed fields")
  raw <- data$value
  if (any(!grepl("^[+-]?([0-9]+[.]?[0-9]*|[.][0-9]+)([eE][+-]?[0-9]+)?$", raw)))
    stop("Use decimal measurements")
  data$value <- as.numeric(raw)
  if (length(unique(data$value)) < 2L || any(!is.finite(data$value) | abs(data$value) > 1e10 |
      (abs(data$value) < 1e-10 & grepl("[1-9]", sub("[Ee].*", "", raw)))))
    stop("Supply finite measurements with variation in practical units")
  groups <- unique(data$group)
  data$i <- match(data$group, groups)
  n <- tabulate(data$i)
  if (length(groups) > 6L || max(n) > 250L)
    stop("Use 1-6 groups and at most 250 observations per group")
  fills <- if (length(card) == 1 && is.null(opts$colors)) rep(card, length(groups)) else
    figure_colours(opts, groups)
  key <- data.frame(i = seq_along(n), group = groups, n = n, fill = unname(fills))
  list(rows = data, key = key)
}

distribution_theme <- function(font) {
  sizes <- list(label = 8.7, heading = 9.4, panel = 10.5)
  figure_theme(list(font = font, axis_pt = .60, sizes = sizes)) +
    ggplot2::theme(legend.position = "none")
}

distribution_axis <- function(limits, n) {
  breaks <- pretty(limits, n = n)
  breaks <- breaks[breaks >= limits[1] & breaks <= limits[2]]
  labels <- format(breaks, trim = TRUE, scientific = FALSE)
  if (!length(labels) || any(nchar(labels) > 7) || anyDuplicated(labels))
    stop("Rescale measurements to give short, unambiguous ticks")
  list(at = breaks, labels = labels)
}

make_ridge <- function(data, unit, card, opts) {
  parts <- distribution_rows(data, card, opts)
  d <- parts$rows
  key <- parts$key
  k <- nrow(key)
  bw <- opts$bw
  if (length(bw) != 1 || !is.numeric(bw) || !is.finite(bw) || bw <= 0)
    stop("Supply one positive Gaussian bandwidth in the measurement unit")
  values <- lapply(key$i, function(i) d$value[d$i == i])
  if (any(key$n < 8) || any(vapply(values, function(x) length(unique(x)), 1L) < 3))
    stop("Each ridge requires at least eight records and three distinct readings")
  limits <- range(d$value) + c(-3, 3) * bw
  if (!is.finite(diff(limits)) || diff(limits) > 120 * bw)
    stop("The requested bandwidth needs a finer density grid")
  x <- distribution_axis(limits, 7)
  key$y <- rev(key$i)
  # One grid and one vertical multiplier preserve differences in peak height.
  curves <- do.call(rbind, lapply(key$i, function(i) {
    den <- stats::density(values[[i]], bw = bw, n = 481, from = limits[1], to = limits[2])
    data.frame(x = den$x, y = key$y[i], density = den$y, ink = key$fill[i])
  }))
  peak <- max(curves$density)
  curves$height <- .76 * curves$density / peak
  rug <- stats::aggregate(list(count = d$i), d[c("i", "value")], length)
  rug$y <- key$y[rug$i]
  rug$depth <- .13 + .09 * (rug$count - 1) / max(1, max(rug$count) - 1)
  grey <- if (isTRUE(opts$strict)) "#000000" else opts$tint("#000000", 60)
  counts <- paste0("n = ", key$n)
  p <- ggplot2::ggplot(curves, ggplot2::aes(x, y, group = y)) +
    ggridges::geom_ridgeline(ggplot2::aes(height = height, fill = ink),
                            colour = "black", linewidth = .26) +
    ggplot2::geom_segment(data = rug, inherit.aes = FALSE, colour = grey,
      ggplot2::aes(x = value, xend = value, y = y, yend = y - depth), linewidth = .17) +
    ggplot2::scale_fill_identity() +
    ggplot2::scale_x_continuous(unit, limits = limits, breaks = x$at, labels = x$labels,
                                expand = ggplot2::expansion(0)) +
    ggplot2::scale_y_continuous(NULL, breaks = key$y, labels = key$group,
      sec.axis = ggplot2::dup_axis(name = NULL, breaks = key$y, labels = counts),
      limits = c(.64, k + .78), expand = ggplot2::expansion(0)) +
    distribution_theme(opts$font) +
    ggplot2::theme(axis.text.y.left = ggplot2::element_text(face = "bold", vjust = .25),
                   axis.text.y.right = ggplot2::element_text(size = 8.3, vjust = .25),
                   axis.title.x = ggplot2::element_text(margin = ggplot2::margin(t = 4.5)),
                   axis.line.y = ggplot2::element_blank(), axis.ticks.y = ggplot2::element_blank())
  list(width = if (is.null(opts$width)) 89 else opts$width, height = 14 + 7 * k,
       draw = function() print(p), labels = c(key$group, counts, x$labels, unit),
       evidence = list(groups = key, limits = limits, kernel = "Gaussian", bw = bw,
                       grid = 481, peak = peak, ticks = rug))
}

make_swarm <- function(data, unit, card, opts) {
  parts <- distribution_rows(data, card, opts)
  d <- parts$rows
  key <- parts$key
  k <- nrow(key)
  q <- t(vapply(key$i, function(i)
    stats::quantile(d$value[d$i == i], c(.25, .5, .75), type = 7, names = FALSE), numeric(3)))
  key[c("q1", "median", "q3")] <- q
  width <- if (is.null(opts$width)) max(89, 15 + 20 * k) else opts$width
  if (!is.finite(width) || width < 89) stop("Swarm width must be at least 89 mm")
  height <- 83
  limits <- range(d$value)
  limits <- limits + c(-.05, .05) * diff(limits)
  y <- distribution_axis(limits, 6)
  counts <- paste0("n = ", key$n)
  xlabels <- paste(key$group, counts, sep = "\n")
  d$fill <- key$fill[d$i]
  d <- d[order(d$i), ]
  # ggbeeswarm uses a fraction of each axis range. Reserve space for the
  # quartile boxes and calibrate the two axes to the paper size in mm.
  w <- width - 16
  h <- height - 14
  yrange <- mean(limits) + c(-.5, .5) * diff(limits) * w / h
  # ggplot_build() can otherwise create Rplots.pdf when called outside a device.
  if (grDevices::dev.cur() == 1L) {
    grDevices::pdf(NULL)
    on.exit(grDevices::dev.off())
  }
  canvas <- ggplot2::ggplot(d) +
      ggplot2::scale_fill_identity() +
      ggplot2::scale_x_continuous(NULL, limits = c(.5, k + .5), breaks = key$i, labels = xlabels) +
      ggplot2::scale_y_continuous(unit, limits = yrange, breaks = y$at, labels = y$labels) +
      ggplot2::coord_cartesian(ylim = limits, expand = FALSE) +
      distribution_theme(opts$font) +
      ggplot2::theme(axis.text.x = ggplot2::element_text(lineheight = 1.16),
                     axis.ticks.x = ggplot2::element_blank())
  for (pitch in c(1.9, 1.7, 1.5, 1.35, 1.2, 1.1)) {
    size <- (pitch - .46) / .75
    p <- canvas + ggbeeswarm::geom_beeswarm(ggplot2::aes(i + .11, value, fill = fill),
      shape = 21, stroke = .3, size = size, cex = 100 * pitch / w,
      orientation = "x", side = -1, preserve.data.axis = TRUE, priority = "ascending")
    swarm <- ggplot2::ggplot_build(p)$data[[1]]
    delta <- swarm$x - d$i
    pad <- pitch * k / (2 * w)
    # Centre each cloud and its box together, including the left point radius.
    left <- as.numeric(tapply(delta, d$i, min)) - pad
    if (all(is.finite(delta)) && all(.36 - left < .96) && max(delta) < .19 - pad) break
    p <- NULL
  }
  if (is.null(p)) stop("Points too dense for this width. Enlarge or use a histogram")
  stopifnot(identical(swarm$y, d$value), all(swarm$fill == d$fill))
  shift <- -(left + .36) / 2
  d$x <- swarm$x + shift[d$i]
  key$box_left <- key$i + .21 + shift
  key$box_right <- key$i + .36 + shift
  key$box <- if (isTRUE(opts$strict)) key$fill else
    vapply(key$fill, function(ink) opts$tint(ink, 40), character(1))
  key$median_ink <- figure_foreground(key$box)
  p <- canvas +
    ggplot2::geom_point(data = d, ggplot2::aes(x, value, fill = fill),
                        shape = 21, stroke = .3, size = size) +
    ggplot2::geom_rect(data = key, colour = "black", linewidth = .25,
      ggplot2::aes(xmin = box_left, xmax = box_right, ymin = q1, ymax = q3, fill = box)) +
    ggplot2::geom_segment(data = key, linewidth = .5,
      ggplot2::aes(x = box_left, xend = box_right, y = median, yend = median, colour = median_ink)) +
    ggplot2::scale_colour_identity()
  list(width = width, height = height, draw = function() print(p),
       labels = c(key$group, counts, y$labels, unit),
       evidence = list(groups = key, limits = limits, quantile_type = 7, pitch_mm = pitch,
                       points = data.frame(id = d$id, x = d$x, value = d$value, fill = d$fill)))
}
