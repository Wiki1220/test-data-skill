args <- commandArgs(trailingOnly = TRUE)
if (length(args) != 2) {
  stop("Usage: run_sem_validate.R <spec.json> <output.json>")
}

options(Ncpus = 1, mc.cores = 1)
assignInNamespace("detectCores", function(all.tests = FALSE, logical = TRUE) 2L, ns = "parallel")

spec <- jsonlite::fromJSON(args[[1]], simplifyVector = FALSE)
output_path <- args[[2]]

tests <- tolower(unlist(spec$tests))
data <- read.csv(spec$observed_data_path, check.names = FALSE)
result <- list()

build_composites <- function(data, constructs) {
  composite_data <- data.frame(row_id = seq_len(nrow(data)))
  for (construct in constructs) {
    construct_name <- construct$name
    items <- unlist(construct$items)
    composite_data[[construct_name]] <- rowMeans(data[, items, drop = FALSE])
  }
  composite_data$row_id <- NULL
  composite_data
}

bootstrap_effects <- function(composite_data, composite_model, samples) {
  predictor <- composite_model$predictor
  mediator <- composite_model$mediator
  outcome <- composite_model$outcome
  moderator <- if (!is.null(composite_model$moderator)) composite_model$moderator else NULL
  controls <- if (!is.null(composite_model$controls)) unlist(composite_model$controls) else character(0)

  interaction_term <- if (!is.null(moderator)) paste0(predictor, ":", moderator) else NULL
  bootstrap_rows <- vector("list", samples)

  for (index in seq_len(samples)) {
    boot_index <- sample(seq_len(nrow(composite_data)), replace = TRUE)
    boot_data <- composite_data[boot_index, , drop = FALSE]
    mediator_formula <- stats::as.formula(
      paste(mediator, "~", paste(c(predictor, controls), collapse = " + "))
    )
    mediator_model <- stats::lm(mediator_formula, data = boot_data)

    outcome_terms <- c(predictor, mediator, controls)
    if (!is.null(moderator)) {
      outcome_terms <- c(outcome_terms, moderator, interaction_term)
    }
    outcome_formula <- stats::as.formula(
      paste(outcome, "~", paste(outcome_terms, collapse = " + "))
    )
    outcome_model <- stats::lm(outcome_formula, data = boot_data)

    a_value <- unname(stats::coef(mediator_model)[[predictor]])
    b_value <- unname(stats::coef(outcome_model)[[mediator]])
    cprime_value <- unname(stats::coef(outcome_model)[[predictor]])
    w_value <- if (!is.null(moderator)) unname(stats::coef(outcome_model)[[moderator]]) else NA_real_
    interaction_value <- if (!is.null(moderator)) unname(stats::coef(outcome_model)[[interaction_term]]) else NA_real_

    bootstrap_rows[[index]] <- data.frame(
      a = a_value,
      b = b_value,
      c_prime = cprime_value,
      w_main = w_value,
      interaction = interaction_value,
      indirect_effect = a_value * b_value
    )
  }

  do.call(rbind, bootstrap_rows)
}

map_target_to_bootstrap_column <- function(target_name, composite_model) {
  predictor <- composite_model$predictor
  mediator <- composite_model$mediator
  outcome <- composite_model$outcome
  moderator <- if (!is.null(composite_model$moderator)) composite_model$moderator else NULL

  if (target_name == paste0(mediator, "~", predictor)) {
    return("a")
  }
  if (target_name == paste0(outcome, "~", mediator)) {
    return("b")
  }
  if (target_name == paste0(outcome, "~", predictor)) {
    return("c_prime")
  }
  if (!is.null(moderator) && target_name == paste0(outcome, "~", moderator)) {
    return("w_main")
  }
  if (!is.null(moderator) && target_name == paste0(outcome, "~", predictor, ":", moderator)) {
    return("interaction")
  }
  if (target_name == "indirect_effect") {
    return("indirect_effect")
  }
  NULL
}

if ("cronbach_alpha" %in% tests) {
  alpha_result <- list()
  for (construct in spec$constructs) {
    construct_name <- construct$name
    items <- unlist(construct$items)
    alpha_value <- psych::alpha(data[, items, drop = FALSE])$total$raw_alpha
    alpha_result[[construct_name]] <- unname(alpha_value)
  }
  result$cronbach_alpha <- alpha_result
}

if ("cfa_fit" %in% tests) {
  fit <- lavaan::cfa(
    spec$lavaan_model,
    data = data,
    std.lv = TRUE,
    parallel = "no",
    ncpus = 1L
  )
  fit_measures <- lavaan::fitMeasures(fit, c("cfi", "tli", "rmsea", "srmr"))
  result$cfa_fit <- as.list(fit_measures)
}

needs_composite <- any(
  c("path_significance", "indirect_effect", "interaction_significance", "confidence_interval_width", "parameter_coverage", "bootstrap_stability") %in% tests
)

if (needs_composite) {
  if (is.null(spec$composite_model)) {
    stop("composite_model is required for regression and bootstrap tests.")
  }

  composite_data <- build_composites(data, spec$constructs)
  composite_model <- spec$composite_model
  predictor <- composite_model$predictor
  mediator <- composite_model$mediator
  outcome <- composite_model$outcome
  moderator <- if (!is.null(composite_model$moderator)) composite_model$moderator else NULL
  controls <- if (!is.null(composite_model$controls)) unlist(composite_model$controls) else character(0)

  mediator_formula <- stats::as.formula(
    paste(mediator, "~", paste(c(predictor, controls), collapse = " + "))
  )
  mediator_fit <- stats::lm(mediator_formula, data = composite_data)

  outcome_terms <- c(predictor, mediator, controls)
  if (!is.null(moderator)) {
    interaction_term <- paste0(predictor, ":", moderator)
    outcome_terms <- c(outcome_terms, moderator, interaction_term)
  } else {
    interaction_term <- NULL
  }
  outcome_formula <- stats::as.formula(
    paste(outcome, "~", paste(outcome_terms, collapse = " + "))
  )
  outcome_fit <- stats::lm(outcome_formula, data = composite_data)

  mediator_coef <- summary(mediator_fit)$coefficients
  outcome_coef <- summary(outcome_fit)$coefficients

  path_result <- list()
  path_result[[paste0(mediator, "~", predictor)]] <- list(
    estimate = unname(mediator_coef[predictor, "Estimate"]),
    std_error = unname(mediator_coef[predictor, "Std. Error"]),
    p_value = unname(mediator_coef[predictor, "Pr(>|t|)"])
  )
  path_result[[paste0(outcome, "~", predictor)]] <- list(
    estimate = unname(outcome_coef[predictor, "Estimate"]),
    std_error = unname(outcome_coef[predictor, "Std. Error"]),
    p_value = unname(outcome_coef[predictor, "Pr(>|t|)"])
  )
  path_result[[paste0(outcome, "~", mediator)]] <- list(
    estimate = unname(outcome_coef[mediator, "Estimate"]),
    std_error = unname(outcome_coef[mediator, "Std. Error"]),
    p_value = unname(outcome_coef[mediator, "Pr(>|t|)"])
  )
  if (!is.null(moderator)) {
    path_result[[paste0(outcome, "~", moderator)]] <- list(
      estimate = unname(outcome_coef[moderator, "Estimate"]),
      std_error = unname(outcome_coef[moderator, "Std. Error"]),
      p_value = unname(outcome_coef[moderator, "Pr(>|t|)"])
    )
    path_result[[paste0(outcome, "~", interaction_term)]] <- list(
      estimate = unname(outcome_coef[interaction_term, "Estimate"]),
      std_error = unname(outcome_coef[interaction_term, "Std. Error"]),
      p_value = unname(outcome_coef[interaction_term, "Pr(>|t|)"])
    )
  }
  if ("path_significance" %in% tests) {
    result$path_significance <- path_result
  }

  bootstrap_samples <- if (!is.null(spec$bootstrap_samples)) as.integer(spec$bootstrap_samples) else 200L
  bootstrap_table <- bootstrap_effects(composite_data, composite_model, bootstrap_samples)

  indirect_estimate <- unname(mediator_coef[predictor, "Estimate"]) * unname(outcome_coef[mediator, "Estimate"])
  indirect_ci <- stats::quantile(bootstrap_table$indirect_effect, probs = c(0.025, 0.975), na.rm = TRUE)
  if ("indirect_effect" %in% tests) {
    result$indirect_effect <- list(
      estimate = indirect_estimate,
      ci_lower = unname(indirect_ci[[1]]),
      ci_upper = unname(indirect_ci[[2]]),
      ci_excludes_zero = unname(indirect_ci[[1]]) > 0 || unname(indirect_ci[[2]]) < 0
    )
  }

  if ("interaction_significance" %in% tests && !is.null(moderator)) {
    interaction_ci <- stats::quantile(bootstrap_table$interaction, probs = c(0.025, 0.975), na.rm = TRUE)
    result$interaction_significance <- list(
      estimate = unname(outcome_coef[interaction_term, "Estimate"]),
      p_value = unname(outcome_coef[interaction_term, "Pr(>|t|)"]),
      ci_lower = unname(interaction_ci[[1]]),
      ci_upper = unname(interaction_ci[[2]])
    )
  }

  if ("confidence_interval_width" %in% tests) {
    ci_widths <- list(
      indirect_effect = unname(indirect_ci[[2]] - indirect_ci[[1]])
    )
    if (!is.null(moderator)) {
      interaction_ci <- stats::quantile(bootstrap_table$interaction, probs = c(0.025, 0.975), na.rm = TRUE)
      ci_widths[[paste0(outcome, "~", interaction_term)]] <- unname(interaction_ci[[2]] - interaction_ci[[1]])
    }
    result$confidence_interval_width <- ci_widths
  }

  if ("bootstrap_stability" %in% tests) {
    stability <- list(
      indirect_effect = list(
        mean = mean(bootstrap_table$indirect_effect, na.rm = TRUE),
        sd = stats::sd(bootstrap_table$indirect_effect, na.rm = TRUE)
      )
    )
    if (!is.null(moderator)) {
      stability[[paste0(outcome, "~", interaction_term)]] <- list(
        mean = mean(bootstrap_table$interaction, na.rm = TRUE),
        sd = stats::sd(bootstrap_table$interaction, na.rm = TRUE)
      )
    }
    result$bootstrap_stability <- stability
  }

  if ("parameter_coverage" %in% tests && !is.null(spec$target_coefficients)) {
    coverage <- list()
    for (target_name in names(spec$target_coefficients)) {
      target_value <- as.numeric(spec$target_coefficients[[target_name]])
      path_column <- map_target_to_bootstrap_column(target_name, composite_model)
      if (!is.null(path_column) && path_column %in% names(bootstrap_table)) {
        ci <- stats::quantile(bootstrap_table[[path_column]], probs = c(0.025, 0.975), na.rm = TRUE)
        coverage[[target_name]] <- list(
          target = target_value,
          ci_lower = unname(ci[[1]]),
          ci_upper = unname(ci[[2]]),
          covered = target_value >= unname(ci[[1]]) && target_value <= unname(ci[[2]])
        )
      }
    }
    result$parameter_coverage <- coverage
  }
}

jsonlite::write_json(result, output_path, auto_unbox = TRUE, pretty = TRUE)
