#This is the hitter dashboard for the Hyannis Harbor Hawks. The app takes college data from the PastSeasonData private dataset on this HuggingFace and 
#cape league data from the same dataset. Access tokens can be found on the passwords document on the operations google account. The app also sources its ui theme from 
#an attatched script called Theme.R

library(shiny)
library(bslib)
library(glue)
library(httr)
library(arrow)
library(dplyr)
library(ggplot2)
library(plotly)
library(DT)
library(gt)
library(gtExtras)
library(tidyr)
library(stringr)
library(scales)
library(mgcv)
library(base64enc)
library(readr)

# Framing app data
framing_combined  <- read.csv("/app/catcher_framing_results.csv")
framing_season    <- read.csv("/app/catcher_framing_by_season.csv")
framing_pitches   <- read.csv("/app/framing_pitches.csv")
throw_stats       <- read.csv("/app/catcher_throw_stats.csv")

ZONE_X    <- 8.5
ZONE_YMIN <- 18
ZONE_YMAX <- 42

source("theme.R")

`%||%` <- function(a, b) if (!is.null(a)) a else b


#Hawks logo
logo_b64 <- base64enc::base64encode("/app/HHLogo.png")
logo_uri <- paste0("data:image/png;base64,", logo_b64)

# ============================================================
# Data Loading 
# ============================================================

#Needed columns for the entire app (NEEDS TO BE UPDATED AS APP PROGRESSES)
needed_cols <- c(
  "Batter", "BatterSide", "BatterTeamName", "BatterLeague", "primary_position",
  "Pitcher", "PitcherThrows", "PitcherLeague", "Date",
  "pitching_plus", "pitcher_pitchingplus", "mean_DRE",
  "Balls", "Strikes", "PitchofPA",
  "TaggedPitchType", "RelSpeed", "stuff_plus",
  "PlateLocSide", "PlateLocHeight",
  "PitchCall", "PlayResult", "KorBB", "AutoHitType",
  "ExitSpeed", "Angle", "Bearing", "Distance",
  "prob_0", "prob_1", "prob_2", "prob_3", "prob_4", "xwOBA", "woba", "slg",
  "is_hit", "is_at_bat", "is_plate_appearance", "is_whiff", "in_zone_whiff",
  "is_hard_hit", "is_k", "is_walk", "on_base", "chase"
)


#Clean bind function (all the data comes in differently)
clean_bind <- function(data) {
  data <- data %>% 
    mutate(
      Date = as.Date(Date),
      across(any_of(c("Time", "Tilt", "UTCTime", "LocalDateTime", "UTCDateTime",
                      "CatchPositionX", "CatchPositionY", "CatchPositionZ",
                      "ThrowPositionX", "ThrowPositionY", "ThrowPositionZ",
                      "BasePositionX", "BasePositionY", "BasePositionZ")), as.character),
      across(starts_with("ThrowTrajectory"), as.character),
    )
  
  if ("UTCDate" %in% names(data)) data$UTCDate <- as.Date(data$UTCDate)
  
  data
}

#------- THE FOLLOWING SECTION GETS CURRENT SEASON CAPE DATA. The data is scraped from https://huggingface.co/spaces/HyannisHarborHawks2/DataScrapeAndClean
# and is deposited directly into the PastSeasonData private dataset on this Huggingface organization. These functions download and combine each CSV that is scraped: 
list_parquet_shards <- function(repo_id, path, token = Sys.getenv("HF_Token")) {
  resp <- GET(
    paste0("https://huggingface.co/api/datasets/", repo_id, "/tree/main/", path),
    add_headers(Authorization = paste("Bearer", token))
  )
  tree <- jsonlite::fromJSON(content(resp, "text", encoding = "UTF-8"))
  tree$path[tree$type == "file" & grepl("\\.parquet$", tree$path)]
}

load_cape_data <- function() {
  repo  <- "HyannisHarborHawksCCBL/PastSeasonData"
  files <- tryCatch(
    list_parquet_shards(repo, "2026_cape/pbp"),
    error = function(e) character(0)
  )
  if (length(files) == 0) return(NULL)
  
  shards <- lapply(files, function(f) {
    tryCatch({
      tmp <- tempfile(fileext = ".parquet")
      GET(paste0("https://huggingface.co/datasets/", repo, "/resolve/main/", f),
          add_headers(Authorization = paste("Bearer", Sys.getenv("HF_Token"))),
          write_disk(tmp, overwrite = TRUE))
      d <- read_parquet(tmp, col_select = c(any_of(needed_cols), starts_with("starts_at_"))); file.remove(tmp); d
    }, error = function(e) NULL)
  })
  shards <- Filter(Negate(is.null), shards)
  if (length(shards) == 0) return(NULL)
  dplyr::bind_rows(lapply(shards, clean_bind))
}

cape_2026_data <- load_cape_data() %>%
  mutate(Date = as.Date(Date))



#Function to download college parquet from private dataset
download_private_parquet <- function(repo_id, filename, max_retries = 3) {
  url     <- paste0("https://huggingface.co/datasets/", repo_id, "/resolve/main/", filename)
  api_key <- Sys.getenv("HF_Token")
  if (api_key == "") stop("HF_Token environment variable is not set.")
  for (attempt in 1:max_retries) {
    tryCatch({
      response <- GET(url, add_headers(Authorization = paste("Bearer", api_key)), timeout(60))
      if (status_code(response) == 200) {
        tmp <- tempfile(fileext = ".parquet")
        writeBin(content(response, "raw"), tmp)
        return(read_parquet(tmp, col_select = c(any_of(needed_cols), starts_with("starts_at_"))))
      } else {
        warning(paste("Attempt", attempt, "failed:", status_code(response)))
      }
    }, error = function(e) {
      warning(paste("Attempt", attempt, "error:", e$message))
      if (attempt < max_retries) Sys.sleep(2)
    })
  }
  stop(paste("Failed after", max_retries, "attempts"))
}

download_private_csv <- function(repo_id, filename, max_retries = 3) {
  url     <- paste0("https://huggingface.co/datasets/", repo_id, "/resolve/main/", filename)
  api_key <- Sys.getenv("HF_Token_SOA")
  if (api_key == "") stop("HF_Token environment variable is not set.")
  for (attempt in 1:max_retries) {
    tryCatch({
      response <- GET(url, add_headers(Authorization = paste("Bearer", api_key)), timeout(60))
      if (status_code(response) == 200) {
        tmp <- tempfile(fileext = ".csv")
        writeBin(content(response, "raw"), tmp)
        return(read.csv(tmp, stringsAsFactors = FALSE, check.names = FALSE))
      } else {
        warning(paste("Attempt", attempt, "failed:", status_code(response)))
      }
    }, error = function(e) {
      warning(paste("Attempt", attempt, "error:", e$message))
      if (attempt < max_retries) Sys.sleep(2)
    })
  }
  stop(paste("Failed after", max_retries, "attempts"))
}

#Download college data
college_2026_data <- download_private_parquet("HyannisHarborHawksCCBL/PastSeasonData", "college_26_clean.parquet") %>%
  mutate(Dataset = "College 2026")

#Combine all data
if (is.null(cape_2026_data)) {
  all_data <- college_2026_data
} else {
  cape_2026_data <- cape_2026_data %>% mutate(Dataset = "Cape 2026")
  all_data <- bind_rows(clean_bind(college_2026_data), clean_bind(cape_2026_data))
}

rm(college_2026_data, cape_2026_data); gc()                   

#Download Strength Of Pitching data 
sop_data <- download_private_csv("HyannisHarborHawksCCBL/StrengthOfArms", "StrengthOfPitching_full.csv")
CURVES_pitch <- download_private_csv("HyannisHarborHawksCCBL/StrengthOfArms", "CURVES_pitch.csv")
CURVES_pitcher <- download_private_csv("HyannisHarborHawksCCBL/StrengthOfArms", "CURVES_pitcher.csv")
pop_rv <- download_private_csv("HyannisHarborHawksCCBL/StrengthOfArms", "pop_rv.csv")
pop_xwoba <- download_private_csv("HyannisHarborHawksCCBL/StrengthOfArms", "pop_xwoba.csv")
# ============================================================
# Hitter Functions
# ============================================================


#Helper Functions ================================================================================ 

#Define pitch colors
pitch_colors <- c(
  "Fastball" = "red", "Changeup" = "green4", "Curveball" = "blue",
  "Slider" = "gold", "Sweeper" = "maroon2", "Splitter" = "lightblue",
  "Cutter" = "brown", "Sinker" = "orange", "Knuckleball" = "#6A89A7"
)

#function to Make color gradients (blue-white-red) for visuals
make_color_fn <- function(min_val, max_val,
                          low_color = "#3661ad", mid_color = "white", high_color = "#d82029") {
  if (is.na(min_val) || is.na(max_val) || min_val == max_val) return(function(x) "white")
  gradient_fn <- col_numeric(
    palette  = c(low_color, mid_color, high_color),
    domain   = c(min_val, max_val),
    na.color = "white"
  )
  function(x) {
    x_clamped <- pmin(pmax(x, min_val, na.rm = TRUE), max_val, na.rm = TRUE)
    ifelse(is.na(x), "white", gradient_fn(x_clamped))
  }
}


#function to make inverse color gradients (red-white-blue) for visuals                                                                    
make_color_fn_reverse <- function(min_val, max_val,
                                  low_color = "#d82029", mid_color = "white", high_color = "#3661ad") {
  make_color_fn(min_val, max_val, low_color, mid_color, high_color)
}


#function to make curve segments for visuals (for IF dirt border and OF fence)                                                              
make_curve_segments <- function(x_start, y_start, x_end, y_end, curvature = 0.3, n = 40) {
  t  <- seq(0, 1, length.out = n)
  cx <- (x_start + x_end) / 2 + curvature * (y_end - y_start)
  cy <- (y_start + y_end) / 2 - curvature * (x_end - x_start)
  x  <- (1 - t)^2 * x_start + 2 * (1 - t) * t * cx + t^2 * x_end
  y  <- (1 - t)^2 * y_start + 2 * (1 - t) * t * cy + t^2 * y_end
  idx <- seq_len(n - 1)
  tibble(x = x[idx], y = y[idx], xend = x[idx + 1], yend = y[idx + 1])
}

#OVERVIEW TAB FUNCTIONS =======================================================================================

#Reference data 
reference_stats <- function(df) {
  df %>% summarise(
    PA        = sum(is_plate_appearance, na.rm = TRUE),
    Avg       = mean(is_hit,    na.rm = TRUE),
    OBP       = mean(on_base,   na.rm = TRUE),
    SLG       = mean(slg,       na.rm = TRUE),
    `Chase%`  = 100 * mean(chase,         na.rm = TRUE),
    `Whiff%`  = 100 * mean(is_whiff,      na.rm = TRUE),
    `Z-Con%`  = 100 * (1 - mean(in_zone_whiff, na.rm = TRUE)),
    `Avg EV`  = mean(ExitSpeed, na.rm = TRUE),
    EV50      = quantile(ExitSpeed, .5, na.rm = TRUE),
    EV90      = quantile(ExitSpeed, .9, na.rm = TRUE),
    `HH%`     = 100 * mean(is_hard_hit, na.rm = TRUE),
    `GB%`     = 100 * (sum((AutoHitType == "GroundBall" & PitchCall == "InPlay"), na.rm = TRUE) /
                         sum(PitchCall == "InPlay", na.rm = TRUE)),
    xwOBAcon  = mean(xwOBA[PitchCall == "InPlay"], na.rm = TRUE),
    xwOBA     = mean(xwOBA, na.rm = TRUE)
  )
}

lg_ref <- reference_stats(all_data)                                                             

#function to create overall hitter summary table                                                                      
batter_summary <- function(data, batter_name) {
  data <- data %>%
    filter(Batter == batter_name) %>%
    mutate(PitchGroup = case_when(
      TaggedPitchType %in% c("Fastball","Cutter","Sinker","FastBall") ~ "Fastball",
      TaggedPitchType %in% c("Slider","Curveball","Sweeper")          ~ "Breaking",
      TaggedPitchType %in% c("Changeup","Splutter","Knuckleball")     ~ "Offspeed",
      TRUE ~ "Other"
    ))
  
  summary_stats <- function(df) {
    df %>% summarise(
      PA        = sum(is_plate_appearance, na.rm = TRUE),
      Avg       = mean(is_hit,    na.rm = TRUE),
      OBP       = mean(on_base,   na.rm = TRUE),
      SLG       = mean(slg,       na.rm = TRUE),
      `Chase%`  = 100 * mean(chase,         na.rm = TRUE),
      `Whiff%`  = 100 * mean(is_whiff,      na.rm = TRUE),
      `Z-Con%`  = 100 * (1 - mean(in_zone_whiff, na.rm = TRUE)),
      `Avg EV`  = mean(ExitSpeed, na.rm = TRUE),
      EV50      = quantile(ExitSpeed, .5, na.rm = TRUE),
      EV90      = quantile(ExitSpeed, .9, na.rm = TRUE),
      `HH%`     = 100 * mean(is_hard_hit, na.rm = TRUE),
      `GB%`     = 100 * (sum((AutoHitType == "GroundBall" & PitchCall == "InPlay"), na.rm = TRUE) /
                           sum(PitchCall == "InPlay", na.rm = TRUE)),
      xwOBAcon  = mean(xwOBA[PitchCall == "InPlay"], na.rm = TRUE),
      xwOBA     = mean(xwOBA, na.rm = TRUE)
    )
  }
  
  pitch_summary      <- data %>% group_by(PitchGroup)    %>% summary_stats() %>% rename(GROUP = PitchGroup)    %>% filter(GROUP != "Other")
  handedness_summary <- data %>% group_by(PitcherThrows) %>% summary_stats() %>% rename(GROUP = PitcherThrows)
  p4_summary         <- data %>% filter(PitcherLeague %in% c("SEC","ACC","BIG10","BIG12")) %>%
    summary_stats() %>% mutate(GROUP = "Vs Power 4")
  overall_summary    <- data %>% summary_stats() %>% mutate(GROUP = "Overall")
  
  full_summary <- bind_rows(pitch_summary, handedness_summary, p4_summary, overall_summary)
  
  full_summary %>%
    gt() %>% gt_theme_espn() %>%
    tab_header(title = paste0("Batter Summary — ", batter_name)) %>%
    tab_options(heading.align = "center") %>%
    sub_missing(missing_text = "—") %>%
    fmt_number(columns = c(Avg, OBP, SLG, xwOBA, xwOBAcon), decimals = 3) %>%
    fmt_number(columns = c(`Chase%`,`Whiff%`,`Z-Con%`,`Avg EV`,EV50,EV90,`HH%`,`GB%`), decimals = 1) %>%
    fmt_number(columns = PA, decimals = 0) %>%
    data_color(columns = `Z-Con%`,  fn = make_color_fn(lg_ref$`Z-Con%`  - 10, lg_ref$`Z-Con%`  + 10)) %>%
    data_color(columns = `Avg EV`,  fn = make_color_fn(lg_ref$`Avg EV`  - 6,  lg_ref$`Avg EV`  + 6))  %>%
    data_color(columns = EV50,      fn = make_color_fn(lg_ref$EV50      - 6,  lg_ref$EV50      + 6))  %>%
    data_color(columns = EV90,      fn = make_color_fn(lg_ref$EV90      - 6,  lg_ref$EV90      + 6))  %>%
    data_color(columns = `HH%`,     fn = make_color_fn(lg_ref$`HH%`     - 12, lg_ref$`HH%`     + 12)) %>%
    data_color(columns = xwOBA,     fn = make_color_fn(lg_ref$xwOBA     - .080, lg_ref$xwOBA   + .040)) %>%
    data_color(columns = xwOBAcon,  fn = make_color_fn(lg_ref$xwOBAcon  - .080, lg_ref$xwOBAcon + .040)) %>%
    data_color(columns = `Chase%`,  fn = make_color_fn_reverse(lg_ref$`Chase%` - 10, lg_ref$`Chase%` + 10)) %>%
    data_color(columns = `Whiff%`,  fn = make_color_fn_reverse(lg_ref$`Whiff%` - 10, lg_ref$`Whiff%` + 10)) %>%
    tab_style(style = cell_text(color = "#002855"),
              locations = cells_body(columns = everything(), rows = everything())) %>%
    tab_style(style = cell_text(color = "#002855"),
              locations = cells_column_labels(columns = everything())) %>%
    tab_style(style = cell_text(color = "#002855", size = px(22)),
              locations = cells_title(groups = "title")) %>%
    tab_style(style = cell_borders(sides = c("top","bottom","left","right"),
                                   color = "#002855", weight = px(.5)),
              locations = cells_body(columns = everything(), rows = everything())) %>%
    tab_style(style = cell_borders(sides = "top",    color = "#002855", weight = px(10)),
              locations = cells_body(rows = GROUP %in% c("Left"))) %>%
    tab_style(style = cell_borders(sides = "bottom", color = "#002855", weight = px(10)),
              locations = cells_body(rows = GROUP %in% c("Right"))) %>%
    tab_style(style = cell_borders(sides = "bottom", color = "#002855", weight = px(10)),
              locations = cells_body(rows = GROUP %in% c("Vs Power 4"))) %>%
    tab_style(style = list(cell_text(weight = "bold"), cell_fill(color = "#f0f0f0")),
              locations = cells_body(rows = GROUP == "Overall")) %>%
    tab_style(style = list(cell_fill(color = "red"),     cell_text(color = "white", weight = "bold")),
              locations = cells_body(columns = GROUP, rows = GROUP == "Fastball")) %>%
    tab_style(style = list(cell_fill(color = "green4"),  cell_text(color = "white", weight = "bold")),
              locations = cells_body(columns = GROUP, rows = GROUP == "Offspeed")) %>%
    tab_style(style = list(cell_fill(color = "blue"),    cell_text(color = "white", weight = "bold")),
              locations = cells_body(columns = GROUP, rows = GROUP == "Breaking")) %>%
    tab_style(style = list(cell_fill(color = "#2962FF"), cell_text(color = "white", weight = "bold")),
              locations = cells_body(columns = GROUP, rows = GROUP == "Right")) %>%
    tab_style(style = list(cell_fill(color = "#C62828"), cell_text(color = "white", weight = "bold")),
              locations = cells_body(columns = GROUP, rows = GROUP == "Left")) %>%
    tab_style(style = list(cell_fill(color = "orange"),  cell_text(color = "white", weight = "bold")),
              locations = cells_body(columns = GROUP, rows = GROUP == "Overall")) %>%
    tab_style(style = list(cell_fill(color = "#555555"), cell_text(color = "white", weight = "bold")),
              locations = cells_body(columns = GROUP, rows = GROUP == "Vs Power 4"))
}

#function to create percentile references for percentile charts                                                                   
get_percentile_refs_hitter <- function(data) {
  data %>%
    group_by(Batter) %>%
    summarise(
      xwOBA          = mean(xwOBA, na.rm = TRUE),
      xBA             = 1 - mean(prob_0, na.rm = TRUE),
      `Avg EV`        = mean(ExitSpeed, na.rm = TRUE),
      `HH%`     = 100 * mean(is_hard_hit, na.rm = TRUE),
      `SS%`   = 100 * sum(PitchCall == "InPlay" & Angle >= 8 & Angle <= 32, na.rm = TRUE) /
        sum(PitchCall == "InPlay", na.rm = TRUE),
      `P-Air%`     = 100 * sum(if_else(BatterSide == "Right", Bearing < -15, Bearing > 15) &
                                 AutoHitType %in% c("FlyBall","LineDrive","Popup") &
                                 PitchCall == "InPlay", na.rm = TRUE) /
        sum(PitchCall == "InPlay", na.rm = TRUE),
      `HR/FB%`        = 100 * sum(AutoHitType == "FlyBall" & PlayResult == "Homerun" &
                                    PitchCall == "InPlay", na.rm = TRUE) /
        sum(AutoHitType == "FlyBall" & PitchCall == "InPlay", na.rm = TRUE),
      `Chase%`        = 100 * mean(chase,         na.rm = TRUE),
      `Whiff%`        = 100 * mean(is_whiff,       na.rm = TRUE),
      `Z-Con%`        = 100 * (1 - mean(in_zone_whiff, na.rm = TRUE)),
      `K%`            = 100 * mean(is_k,           na.rm = TRUE),
      `BB%`           = 100 * mean(is_walk,        na.rm = TRUE),
      number          = sum(is_plate_appearance, na.rm = TRUE),
      .groups = "drop"
    ) %>%
    select(-Batter) %>%
    filter(number >= 10) %>%
    select(-number)
}

#Function to create savant-style percentile chart                                                                    
batter_percentiles <- function(df, batter, summary_ref) {
  batter_split <- df %>%
    filter(!is.na(TaggedPitchType), Batter == batter) %>%
    summarise(
      xwOBA        = mean(xwOBA, na.rm = TRUE),
      xBA           = 1 - mean(prob_0, na.rm = TRUE),
      `Avg EV`      = mean(ExitSpeed, na.rm = TRUE),
      `HH%`   = 100 * mean(is_hard_hit, na.rm = TRUE),
      `SS%` = 100 * sum(PitchCall == "InPlay" & Angle >= 8 & Angle <= 32, na.rm = TRUE) /
        sum(PitchCall == "InPlay", na.rm = TRUE),
      `P-Air%`   = 100 * sum(if_else(BatterSide == "Right", Bearing < -15, Bearing > 15) &
                               AutoHitType %in% c("FlyBall","LineDrive","Popup") &
                               PitchCall == "InPlay", na.rm = TRUE) /
        sum(PitchCall == "InPlay", na.rm = TRUE),
      `HR/FB%`      = 100 * sum(AutoHitType == "FlyBall" & PlayResult == "Homerun" &
                                  PitchCall == "InPlay", na.rm = TRUE) /
        sum(AutoHitType == "FlyBall" & PitchCall == "InPlay", na.rm = TRUE),
      `Chase%`      = 100 * mean(chase,         na.rm = TRUE),
      `Whiff%`      = 100 * mean(is_whiff,       na.rm = TRUE),
      `Z-Con%`      = 100 * (1 - mean(in_zone_whiff, na.rm = TRUE)),
      `K%`          = 100 * mean(is_k,           na.rm = TRUE),
      `BB%`         = 100 * mean(is_walk,        na.rm = TRUE),
      .groups = "drop"
    )
  
  combined <- bind_cols(
    batter_split,
    batter_split %>%
      mutate(across(everything(), ~ {
        if (cur_column() %in% c("Chase%","Whiff%","K%")) {
          round(mean(summary_ref[[cur_column()]] >= .x, na.rm = TRUE) * 100)
        } else {
          round(mean(summary_ref[[cur_column()]] <= .x, na.rm = TRUE) * 100)
        }
      }, .names = "{.col}_percentile")) %>%
      select(matches("_percentile"))
  )
  
  custom_order <- c("xwOBA","xBA","Avg EV","HH%","SS%",
                    "P-Air%","HR/FB%","Chase%","Whiff%","Z-Con%","K%","BB%")
  
  metrics <- combined %>%
    pivot_longer(cols = everything(), names_to = "Metric_Type", values_to = "Value") %>%
    mutate(
      Metric = str_remove(Metric_Type, "_percentile"),
      Type   = ifelse(str_detect(Metric_Type, "_percentile"), "Percentile", "Value")
    ) %>%
    select(Metric, Type, Value) %>%
    pivot_wider(names_from = Type, values_from = Value) %>%
    filter(!is.na(Percentile) & !is.na(Value)) %>%
    mutate(
      Metric = factor(Metric, levels = custom_order),
      color  = gradient_n_pal(c("#164EA7","#c7dcdc","#C8102E"))(Percentile / 100),
      Value  = case_when(
        Metric %in% c("xwOBA","xBA") ~ sprintf("%.3f", Value),
        TRUE ~ sprintf("%.1f", Value)
      )
    )
  
  ggplot(metrics, aes(y = factor(Metric, levels = rev(custom_order)))) +
    geom_tile(aes(x = 50, width = 100), fill = "#c7dcdc", alpha = 0.3, height = 0.25) +
    geom_tile(aes(x = Percentile / 2, width = Percentile, fill = color), height = 0.7) +
    annotate("segment", x = c(10,50,90), xend = c(10,50,90),
             y = 0, yend = length(custom_order) + 0.35,
             color = "white", linewidth = 1.5, alpha = 0.5) +
    geom_segment(aes(x = -2,   xend = -16,
                     y    = as.numeric(factor(Metric, levels = rev(custom_order))) - 0.3,
                     yend = as.numeric(factor(Metric, levels = rev(custom_order))) - 0.3),
                 linetype = "longdash", color = "#399098", linewidth = 1) +
    geom_segment(aes(x = 102,  xend = 113,
                     y    = as.numeric(factor(Metric, levels = rev(custom_order))) - 0.3,
                     yend = as.numeric(factor(Metric, levels = rev(custom_order))) - 0.3),
                 linetype = "longdash", color = "#399098", linewidth = 1) +
    geom_text(aes(x = -3,  label = Metric), hjust = 1, size = 5) +
    geom_text(aes(x = 103, label = Value),  hjust = 0, size = 5) +
    geom_point(aes(x = Percentile, fill = color),
               color = "white", size = 12, shape = 21, stroke = 2.25) +
    geom_text(aes(x = Percentile, label = Percentile),
              size = 4.5, color = "white", fontface = "bold") +
    scale_x_continuous(limits = c(-16, 113), expand = c(0,0)) +
    scale_fill_identity() + scale_color_identity() +
    theme_minimal() +
    theme(axis.text = element_blank(), axis.title = element_blank(),
          panel.grid = element_blank())
}


#Function to create hits spray chart                                                                     
spray_chart <- function(data, batter_name) {
  hits <- data %>%
    filter(Batter == batter_name,
           PlayResult %in% c("Single","Double","Triple","Homerun","HomeRun", "Out", "Error",
                             "Sacrifice", "FieldersChoice")) %>%
    mutate(
      hit_type = case_when(
        PlayResult == "Single"                    ~ "SINGLE",
        PlayResult == "Double"                    ~ "DOUBLE",
        PlayResult == "Triple"                    ~ "TRIPLE",
        PlayResult %in% c("Homerun","HomeRun")    ~ "HOME RUN",
        PlayResult %in% c("Out", "Sacrifice", "FieldersChoice") ~ "OUT",
        PlayResult == "Error" ~ "REACH ON ERROR"
      ),
      hit_type = factor(hit_type, levels = c("SINGLE","DOUBLE","TRIPLE","HOME RUN", "OUT", "REACH ON ERROR")),
      spray_x  = Distance * sin(Bearing * pi / 180),
      spray_y  = Distance * cos(Bearing * pi / 180)
    )
  
  curve1 <- make_curve_segments(89.095,  89.095, -3, 160, curvature =  0.36, n = 60)
  curve2 <- make_curve_segments(-89.095, 89.095,  3, 160, curvature = -0.36, n = 60)
  
  fence_x <- c(0, curve1$x, curve1$xend[nrow(curve1)],
               curve2$xend[nrow(curve2)], rev(curve2$x), 0)
  fence_y <- c(0, curve1$y, curve1$yend[nrow(curve1)],
               curve2$yend[nrow(curve2)], rev(curve2$y), 0)
  
  theta  <- seq(-45, 45, length.out = 100) * pi / 180
  fair_x <- c(0, 350 * sin(theta), 0)
  fair_y <- c(0, 350 * cos(theta), 0)
  
  colors <- c("SINGLE" = "yellow", "DOUBLE" = "orange",
              "TRIPLE" = "purple", "HOME RUN" = "red",
              "OUT" = "#808080", "REACH ON ERROR" = "green2")
  
  p <- ggplot() +
    geom_polygon(aes(x = fair_x, y = fair_y), fill = "#50BA49", alpha = 0.5) +
    geom_polygon(aes(x = fence_x, y = fence_y), fill = "#B06F63", alpha = 0.5) +
    geom_segment(aes(x =  0,      y = 0,      xend =  63.64, yend =  63.64), color = "black", linewidth = .5) +
    geom_segment(aes(x =  63.64,  y = 63.64,  xend =  0,     yend = 127.28), color = "black", linewidth = .5) +
    geom_segment(aes(x =  0,      y = 127.28, xend = -63.64, yend =  63.64), color = "black", linewidth = .5) +
    geom_segment(aes(x = -63.64,  y = 63.64,  xend =  0,     yend =   0),    color = "black", linewidth = .5) +
    geom_segment(data = curve1, aes(x=x,y=y,xend=xend,yend=yend),
                 linewidth=0.6, color="black", lineend="round") +
    geom_segment(data = curve2, aes(x=x,y=y,xend=xend,yend=yend),
                 linewidth=0.6, color="black", lineend="round") +
    geom_segment(aes(x=-1, y=160, xend=1, yend=160), color="black") +
    annotate("text", x=c(-155,155),   y=135, label="200", size=2.5, color="black") +
    annotate("text", x=c(-190,190),   y=170, label="250", size=2.5, color="black") +
    annotate("text", x=c(-227,227),   y=205, label="300", size=2.5, color="black") +
    annotate("text", x=c(-262,262),   y=242, label="350", size=2.5, color="black") +
    annotate("text", x=c(-297,297),   y=277, label="400", size=2.5, color="black") +
    geom_segment(aes(x=0,y=0,xend= 318.2, yend=318.2), color="black", linewidth=0.5) +
    geom_segment(aes(x=0,y=0,xend=-318.2, yend=318.2), color="black", linewidth=0.5) +
    geom_point(data = hits,
               aes(x=spray_x, y=spray_y, fill=hit_type,
                   text=paste0(hit_type,"<br>",
                               "EV: ",   round(ExitSpeed,1),"<br>",
                               "LA: ",   round(Angle,1),    "<br>",
                               "Dist: ", round(Distance,0), " ft<br>",
                               "xwOBA: ",round(xwOBA,3),   "<br>",
                               "Pitch: ",TaggedPitchType)),
               color="black", shape=21, size=3, alpha=0.85, stroke=0.8) +
    scale_fill_manual(values = colors, name = "") +
    labs(title = paste0("Hits Spray Chart — ", batter_name)) +
    ylim(-30, 400) + xlim(-330, 330) + coord_equal() +
    theme_void() +
    theme(plot.title     = element_text(hjust=0.5, face="bold", size=16),
          legend.position = "right",
          plot.background = element_rect(fill="white", color=NA))
  
  ggplotly(p, tooltip="text") %>% layout(hovermode="closest")
  
} 

#SWING DESCISIONS TAB FUNCTIONS =======================================================================================


#Function to create visialization for strike zone subzones (heart, shadow, chase)
plot_zone_boxes <- function(data, player_name) {
  
  #Function to scale to percentages
  pct <- function(x) ifelse(is.na(x), "—", scales::percent(x, accuracy = 0.1))
  
  #Create dataframe of fangraphs defined strike zone subsections
  df <- data %>%
    filter(Batter == player_name,
           !is.na(PlateLocSide), !is.na(PlateLocHeight)) %>%
    mutate(
      in_heart  = abs(PlateLocSide) <= 6.7  &
        PlateLocHeight >= 22 & PlateLocHeight <= 38, #inner 67% of the zone
      in_shadow = abs(PlateLocSide) <= 13.3 &
        PlateLocHeight >= 14 & PlateLocHeight <= 46 & # total 133% of the zone (extends past strike zone)
        !in_heart,
      in_chase  = abs(PlateLocSide) <= 20   &
        PlateLocHeight >= 6  & PlateLocHeight <= 54 & # 200% of zone
        !in_heart & !in_shadow,
      is_swing   = PitchCall %in% c("StrikeSwinging","FoulBallNotFieldable","InPlay",
                                    "FoulBallFieldable","FoulBall"),
      is_whiff   = PitchCall == "StrikeSwinging",
      swing_result = case_when(
        is_swing & !is_whiff ~ "Contact (inc. fouls)",
        is_whiff             ~ "Whiff",
        TRUE                 ~ "Take"
      ),
      swing_result = factor(swing_result, levels = c("Take","Contact (inc. fouls)","Whiff"))
    )
  
  #Determine batter handedness from BatterSide (predominant stance)
  sides    <- if ("BatterSide" %in% names(df)) df$BatterSide[!is.na(df$BatterSide)] else character(0)
  is_lefty <- length(sides) > 0 && names(sort(table(sides), decreasing = TRUE))[1] == "Left"
  side_abbr <- if (is_lefty) "LHH" else "RHH"
  inside_x  <- if (is_lefty) -14 else  14
  outside_x <- if (is_lefty)  14 else -14
  
  # Summary for labels
  zone_summ <- function(d, flag) {
    sub <- d[d[[flag]], ]
    list(swing = mean(sub$is_swing, na.rm = TRUE),
         contact = mean((sub$is_swing & !sub$is_whiff)[sub$is_swing], na.rm = TRUE))
  }
  
  #Summarizing stats
  h <- zone_summ(df, "in_heart"); s <- zone_summ(df, "in_shadow"); c <- zone_summ(df, "in_chase")
  
  #Creating zone dimensions
  boxes <- tibble(
    xmin = c(-20,  -13.3, -6.7),
    xmax = c( 20,   13.3,  6.7),
    ymin = c(  6,    14,   22),
    ymax = c( 54,    46,   38),
    fill = c("#F5C4B3", "#FAC775", "#9FE1CB")
  )
  
  #Generating labels for visualization
  labels <- tibble(
    x   = c(0, 0, 0),
    y   = c(36, 44, 50),
    lab = c(paste0("Heart · Sw ",  pct(h$swing), " · Ct ", pct(h$contact)),
            paste0("Shadow · Sw ", pct(s$swing), " · Ct ", pct(s$contact)),
            paste0("Chase · Sw ",  pct(c$swing), " · Ct ", pct(c$contact))),
    col = c("#085041", "#633806", "#712B13")
  )
  
  point_cols <- c("Take" = "#888780",
                  "Contact (inc. fouls)" = "#185FA5",
                  "Whiff" = "#A32D2D")
  
  #Visualization
  ggplot() +
    geom_rect(data = boxes,
              aes(xmin = xmin, xmax = xmax, ymin = ymin, ymax = ymax, fill = fill),
              color = "white", linewidth = 0.6, alpha = 0.55) +
    scale_fill_identity() +
    
    annotate("rect", xmin = -10, xmax = 10, ymin = 18, ymax = 42,
             fill = NA, color = "black", linewidth = 0.9, linetype = "dashed") +
    annotate("rect", xmin = -6.7, xmax = 6.7, ymin = 22, ymax = 38,
             fill = NA, color = "#1D9E75", linewidth = 0.8) +
    
    coord_fixed(ratio = 1, xlim = c(-22, 22), ylim = c(-3, 56)) +
    
    geom_point(data = df,
               aes(x = PlateLocSide, y = PlateLocHeight, color = swing_result),
               size = 2.5, alpha = 0.5) +
    scale_color_manual(values = point_cols, name = NULL) +
    
    geom_label(data = labels, aes(x = x, y = y, label = lab),
               color = labels$col, size = 2.7, fill = "white",
               alpha = 0.75, label.size = 0, fontface = "plain") +
    
    #Home plate flipped for pitcher's perspective (point faces up)
    annotate("polygon",
             x = c(-8.5, 8.5, 8.5, 0, -8.5),
             y = c(6, 6, 8, 10, 8),
             fill = "gray85", color = "gray55", linewidth = 0.4) +
    
    #Inside/outside guide reactive to this batter's stance (pitcher's perspective)
    annotate("text", x = inside_x,  y = -1, label = paste0("Inside\n(", side_abbr, ")"),
             size = 2.6, color = "gray40", fontface = "italic", lineheight = 0.9) +
    annotate("text", x = outside_x, y = -1, label = paste0("Outside\n(", side_abbr, ")"),
             size = 2.6, color = "gray40", fontface = "italic", lineheight = 0.9) +
    
    labs(
      title    = paste0(player_name, " — Zone Breakdown"),
      subtitle = paste0(nrow(df), " Pitches  ·  Pitcher's Perspective  ·  ", side_abbr)
    ) +
    theme_void(base_size = 11) +
    theme(
      plot.title      = element_text(face = "bold", size = 13, hjust = 0.5),
      plot.subtitle   = element_text(color = "gray50", size = 10, hjust = 0.5),
      legend.position = "bottom",
      plot.margin     = margin(10, 10, 10, 10)
    )
}


#Function to get league baselines for swing descisions for conditional formatting
league_sd_baselines <- function(data, min_pa, k = 1) {
  
  #Handle NaN
  safe_mean <- function(x) { r <- mean(x, na.rm = TRUE); if (is.nan(r)) NA_real_ else r }
  
  #Main aggregation per batter
  batter_means <- data %>%
    filter(!is.na(PlateLocSide), !is.na(PlateLocHeight)) %>%
    mutate(
      in_zone   = abs(PlateLocSide) <= 10   & PlateLocHeight >= 18 & PlateLocHeight <= 42,
      in_heart  = abs(PlateLocSide) <= 6.7  & PlateLocHeight >= 22 & PlateLocHeight <= 38,
      in_shadow = abs(PlateLocSide) <= 13.3 & PlateLocHeight >= 14 & PlateLocHeight <= 46 & !in_heart,
      in_chase  = abs(PlateLocSide) <= 20   & PlateLocHeight >= 6  & PlateLocHeight <= 54 & !in_heart & !in_shadow,
      in_waste  = !in_heart & !in_shadow & !in_chase,
      is_swing   = PitchCall %in% c("StrikeSwinging","FoulBallNotFieldable","InPlay",
                                    "FoulBallFieldable","FoulBall"),
      is_whiff   = PitchCall == "StrikeSwinging",
      is_contact = is_swing & !is_whiff,
      is_in_play = PitchCall == "InPlay",
      is_ball    = PitchCall %in% c("BallCalled","BallinDirt","BallIntentional",
                                    "AutomaticBall","HitByPitch"),
      is_first   = PitchofPA == 1,
      is_pa = PitchCall %in% c("InPlay","HitByPitch") | KorBB %in% c("Strikeout","Walk") |
        PlayResult %in% c("StrikeoutSwinging","StrikeoutLooking")
    ) %>%
    group_by(Batter) %>%
    summarise(
      PA = sum(is_pa, na.rm = TRUE),
      `O-Swing%`   = safe_mean(is_swing[!in_zone]),
      `Z-Swing%`   = safe_mean(is_swing[in_zone]),
      `Swing%`     = safe_mean(is_swing),
      `O-Contact%` = safe_mean(is_contact[!in_zone & is_swing]),
      `Z-Contact%` = safe_mean(is_contact[in_zone  & is_swing]),
      `Contact%`   = safe_mean(is_contact[is_swing]),
      `Zone%`      = safe_mean(in_zone),
      `In-Play%`   = safe_mean(is_in_play[is_swing]),
      `P Per PA`   = n() / sum(is_plate_appearance, na.rm = TRUE),
      `F-Strike%`  = safe_mean(!is_ball[is_first]),
      `SwStr%`     = safe_mean(is_whiff),
      `CStr%`      = safe_mean(PitchCall == "StrikeCalled"),
      `CSW%`       = safe_mean(PitchCall %in% c("StrikeSwinging","StrikeCalled")),
      `H-Swing%`   = safe_mean(is_swing[in_heart]),
      `H-Contact%` = safe_mean(is_contact[in_heart  & is_swing]),
      `H-Zone%`    = safe_mean(in_heart),
      `S-Swing%`   = safe_mean(is_swing[in_shadow]),
      `S-Contact%` = safe_mean(is_contact[in_shadow & is_swing]),
      `S-Zone%`    = safe_mean(in_shadow),
      `C-Swing%`   = safe_mean(is_swing[in_chase]),
      `C-Contact%` = safe_mean(is_contact[in_chase  & is_swing]),
      `C-Zone%`    = safe_mean(in_chase),
      `W-Swing%`   = safe_mean(is_swing[in_waste]),
      `W-Contact%` = safe_mean(is_contact[in_waste  & is_swing]),
      `W-Zone%`    = safe_mean(in_waste),
      .groups = "drop"
    ) %>%
    filter(PA >= min_pa)
  
  #Aggregate
  cols <- setdiff(names(batter_means), c("Batter", "PA"))
  tibble(
    metric = cols,
    n      = nrow(batter_means),
    mean   = sapply(batter_means[cols], mean, na.rm = TRUE),
    sd     = sapply(batter_means[cols], sd,   na.rm = TRUE)
  ) %>%
    mutate(low = mean - k * sd, high = mean + k * sd)
}


#creates plate discipline and swing descisions metrics tables. Takes arguments data (df), plauyer_name,
# baseline_df (from previous function, null by default) and reverse_metrics (nothing by default, character string vector of 
# metrics which are better to have low of)
discipline_tables <- function(data, player_name, baseline_df = NULL, reverse_metrics = character(0)) {
  
  #colors
  orange <- "#F25B00"; blue <- "#164EA7"; navy <- "#002855"; low_color <- "#3661ad"; high_color <- "#d82029"
  
  #NaN handling
  safe_mean <- function(x) { result <- mean(x, na.rm = TRUE); if (is.nan(result)) NA_real_ else result }
  
  #main aggregation
  player_data <- data %>%
    filter(Batter == player_name, !is.na(PlateLocSide), !is.na(PlateLocHeight)) %>%
    mutate(
      in_zone   = abs(PlateLocSide) <= 10   & PlateLocHeight >= 18 & PlateLocHeight <= 42,
      in_heart  = abs(PlateLocSide) <= 6.7  & PlateLocHeight >= 22 & PlateLocHeight <= 38,
      in_shadow = abs(PlateLocSide) <= 13.3 & PlateLocHeight >= 14 & PlateLocHeight <= 46 & !in_heart,
      in_chase  = abs(PlateLocSide) <= 20   & PlateLocHeight >= 6  & PlateLocHeight <= 54 & !in_heart & !in_shadow,
      in_waste  = !in_heart & !in_shadow & !in_chase,
      is_swing   = PitchCall %in% c("StrikeSwinging","FoulBallNotFieldable","InPlay",
                                    "FoulBallFieldable","FoulBall"),
      is_whiff   = PitchCall == "StrikeSwinging",
      is_contact = is_swing & !is_whiff,
      is_in_play = PitchCall == "InPlay",
      is_ball    = PitchCall %in% c("BallCalled","BallinDirt","BallIntentional",
                                    "AutomaticBall","HitByPitch"),
      is_first   = PitchofPA == 1
    )
  
  #list of swings
  swings <- player_data$is_swing
  
  #swing decisions table
  discipline_row <- tibble(
    `O-Swing%`=safe_mean(swings[!player_data$in_zone]),
    `Z-Swing%`=safe_mean(swings[player_data$in_zone]),
    `Swing%`=safe_mean(swings),
    `O-Contact%`=safe_mean(player_data$is_contact[!player_data$in_zone & swings]),
    `Z-Contact%`=safe_mean(player_data$is_contact[player_data$in_zone & swings]),
    `Contact%`=safe_mean(player_data$is_contact[swings]),
    `In-Play%`=safe_mean(player_data$is_in_play[player_data$is_swing]),
    `P Per PA`= nrow(player_data) / sum(player_data$is_plate_appearance, na.rm = TRUE),
    `Zone%`=safe_mean(player_data$in_zone),
    `F-Strike%`=safe_mean(!player_data$is_ball[player_data$is_first]),
    `SwStr%`=safe_mean(player_data$is_whiff),
    `CStr%`=safe_mean(player_data$PitchCall=="StrikeCalled"),
    `CSW%`=safe_mean(player_data$PitchCall %in% c("StrikeSwinging","StrikeCalled"))
  )
  
  zone_flags <- list(Heart=player_data$in_heart, Shadow=player_data$in_shadow, Chase=player_data$in_chase, Waste=player_data$in_waste)
  zone_tbl <- tibble(
    Zone = names(zone_flags),
    `Swing%`   = sapply(zone_flags, function(zone_flag) safe_mean(swings[zone_flag])),
    `Contact%` = sapply(zone_flags, function(zone_flag) safe_mean(player_data$is_contact[zone_flag & swings])),
    `Zone%`    = sapply(zone_flags, function(zone_flag) safe_mean(zone_flag))
  )
  
  #Format display name: first initial of first word + everything else
  fmt_name <- function(nm) {
    parts <- strsplit(nm, "\\s+")[[1]]
    if (length(parts) <= 1) nm else paste0(substr(parts[1], 1, 1), ". ", paste(parts[-1], collapse = " "))
  }
  
  #Build display table: player row + optional league-average row
  disc_display <- bind_cols(tibble(Name = fmt_name(player_name)), discipline_row)
  if (!is.null(baseline_df)) {
    lg_vals <- sapply(names(discipline_row), function(mc) {
      b <- baseline_df[baseline_df$metric == mc, ]
      if (nrow(b) == 1) b$mean else NA_real_
    })
    lg_row <- as_tibble(as.list(lg_vals))
    names(lg_row) <- names(discipline_row)
    disc_display <- bind_rows(disc_display,
                              bind_cols(tibble(Name = "Lg. Avg."), lg_row))
  }
  
  #Function to reverse the specified features from blue-white-red to red-white-blue
  palette_fn <- function(is_reversed) if (is_reversed) c(high_color,"white",low_color) else c(low_color,"white",high_color)
  #Function to fix the black text on the pivoted table
  text_for <- function(hex) {
    rgb <- grDevices::col2rgb(hex)
    lum <- (0.299 * rgb[1] + 0.587 * rgb[2] + 0.114 * rgb[3]) / 255
    if (lum < 0.5) "white" else navy
  }
  
  #Theme for the GT Table
  apply_hawks_theme <- function(gt_table, dividers, title) {
    gt_table %>% gt_theme_espn() %>% tab_header(title = title) %>%
      tab_options(heading.align = "center", table.width = pct(100), data_row.padding = px(12)) %>%
      fmt_percent(columns = where(is.numeric) & !any_of("P Per PA"), decimals = 1) %>%
      fmt_number(columns = any_of("P Per PA"), decimals = 2) %>%
      tab_style(cell_text(color = navy), cells_body()) %>%
      tab_style(list(cell_fill(color = blue), cell_text(color = "white", weight = "bold")),
                cells_column_labels()) %>%
      tab_style(cell_text(color = blue, size = px(22), weight = "bold"), cells_title("title")) %>%
      tab_style(cell_borders(sides = c("top","bottom","left","right"),
                             color = navy, weight = px(.5)), cells_body()) %>%
      tab_style(cell_borders(sides = "right", color = orange, weight = px(1)),
                cells_body(columns = all_of(dividers))) %>%
      tab_style(cell_borders(sides = "right", color = orange, weight = px(1)),
                cells_column_labels(columns = all_of(dividers)))
  }
  
  discipline_gt <- disc_display %>% gt() %>%
    apply_hawks_theme(c("Name","Swing%","Zone%"), paste0("Plate Discipline — ", player_name)) %>%
    tab_style(list(cell_fill(color = "#f0f0f0"), cell_text(style = "italic", color = navy)),
              cells_body(rows = 2))
  
  zone_gt <- zone_tbl %>% gt() %>%
    apply_hawks_theme("Zone", paste0("Strike Zone Breakdown — ", player_name)) %>%
    tab_style(list(cell_fill(color = orange, alpha = 0.7), cell_text(weight = "bold")),
              cells_body(columns = Zone))
  
  #Conditional formatting based on the league baseline dataframe (argument)
  if (!is.null(baseline_df)) {
    #Discipline table: color the player row only (row 1), leave Lg. Avg. plain
    for (metric_col in intersect(baseline_df$metric, names(discipline_row))) {
      baseline <- baseline_df[baseline_df$metric == metric_col, ]; if (is.na(baseline$sd) || baseline$sd == 0) next
      cell_value <- discipline_row[[metric_col]][1]; if (is.na(cell_value)) next
      fill_color <- col_numeric(palette_fn(metric_col %in% reverse_metrics),
                                domain = c(baseline$low, baseline$high))(min(max(cell_value, baseline$low), baseline$high))
      discipline_gt <- discipline_gt %>%
        tab_style(list(cell_fill(color = fill_color), cell_text(color = text_for(fill_color))),
                  cells_body(columns = all_of(metric_col), rows = 1))
    }
    
    #Pivot table so zones and rows are conditionally format
    for (i in seq_len(nrow(zone_tbl))) {
      zone_letter <- substr(zone_tbl$Zone[i], 1, 1)
      for (stat_col in c("Swing%","Contact%","Zone%")) {
        metric_name <- paste0(zone_letter, "-", stat_col); baseline <- baseline_df[baseline_df$metric == metric_name, ]
        cell_value <- zone_tbl[[stat_col]][i]
        if (nrow(baseline) == 0 || is.na(baseline$sd) || baseline$sd == 0 || is.na(cell_value)) next
        fill_color <- col_numeric(palette_fn(metric_name %in% reverse_metrics),
                                  domain = c(baseline$low, baseline$high))(min(max(cell_value, baseline$low), baseline$high))
        zone_gt <- zone_gt %>%
          tab_style(list(cell_fill(color = fill_color),
                         cell_text(color = text_for(fill_color))),
                    cells_body(columns = all_of(stat_col), rows = i))
      }
    }
  }
  
  #Return list of tables
  list(discipline = discipline_gt, zones = zone_gt)
}


#QUALITY OF CONTACT TAB FUNCTIONS ============================================================================================

#Funciton that creates a heatzone plot for exit velocity by launch angle
plot_ev_la <- function(data, player_name, limits = c(65, 110)) {
  
  #Define midpoint for color gradient
  midpoint <- mean(data$ExitSpeed, na.rm = TRUE)
  
  #Take only batted ball data of the player
  bb <- data %>%
    filter(Batter == player_name, PitchCall == "InPlay",
           !is.na(ExitSpeed), !is.na(Angle)) %>%
    mutate(px = ExitSpeed * cos(Angle * pi / 180),
           py = ExitSpeed * sin(Angle * pi / 180))
  
  #Guard in case of too few observations
  if (nrow(bb) < 30) {
    return(
      ggplot() + theme_void() +
        annotate("text", x = 0, y = 0, label = "Not enough data\n(min. 30 batted balls)",
                 size = 5, color = "gray50", lineheight = 0.9)
    )
  }
  
  #Values for visualization
  ring_vals <- c(60, 70, 80, 90, 100, 110, 120)
  ang_vals  <- c(-90, -60, -30, 0, 30, 60, 90)
  rmax <- max(ring_vals)
  
  #Fits a simple GAM to smoothle predict exit velo as a function of the player's launch angle.
  #In the app, if there are less than 30 batted balls the plot will show "Not enough data",
  #So it needs to be inside this try/catch
  fit <- tryCatch(
    mgcv::gam(ExitSpeed ~ s(Angle, k = 10), data = bb),
    error = function(e) NULL
  )
  if (is.null(fit)) {
    return(
      ggplot() + theme_void() +
        annotate("text", x = 0, y = 0, label = "Model could not be fit",
                 size = 5, color = "gray50")
    )
  }
  
  #Creates dimensions of the graph
  field <- expand_grid(px = seq(0, rmax, length.out = 300),
                       py = seq(-rmax, rmax, length.out = 600)) %>%
    mutate(radius = sqrt(px^2 + py^2),
           la = atan2(py, px) * 180 / pi,
           ev = as.numeric(predict(fit, newdata = data.frame(Angle = la))),
           ev = ifelse(radius > rmax, NA, ev))
  
  th <- seq(-90, 90, length.out = 120) * pi / 180
  ring_df  <- expand_grid(r = ring_vals, th = th) %>% mutate(x = r * cos(th), y = r * sin(th))
  spoke_df <- tibble(a = ang_vals) %>% mutate(x1 = rmax * cos(a*pi/180), y1 = rmax * sin(a*pi/180))
  ev_lab   <- tibble(r = ring_vals, x = -2, y = r)
  ang_lab  <- tibble(a = ang_vals, x = (rmax + 9) * cos(a*pi/180),
                     y = (rmax + 9) * sin(a*pi/180), lab = paste0(a, "°"))
  
  #Visualization code
  ggplot() +
    geom_raster(data = field, aes(px, py, fill = ev)) +
    scale_fill_gradient2(low = "#2166ac", mid = "white", high = "#b2182b",
                         midpoint = midpoint, limits = limits, oob = scales::squish,
                         na.value = "transparent", name = "Exit velo") +
    
    geom_path(data = ring_df, aes(x, y, group = r), color = "grey60", linewidth = 0.3) +
    geom_segment(data = spoke_df, aes(x = 0, y = 0, xend = x1, yend = y1),
                 color = "grey60", linewidth = 0.3) +
    geom_point(data = bb, aes(px, py), size = 1.3, alpha = 0.65,
               color = "white", fill = "black", shape = 21) +
    geom_text(data = ev_lab, aes(x, y, label = r), hjust = 1.2, size = 3, color = "grey30") +
    geom_text(data = ang_lab, aes(x, y, label = lab), size = 3, color = "grey30") +
    
    coord_fixed(xlim = c(-15, rmax + 18), ylim = c(-rmax - 12, rmax + 12)) +
    labs(title = player_name,
         subtitle = paste0("Exit velocity by launch angle  ·  ", nrow(bb), " batted balls")) +
    theme_void(base_size = 12) +
    theme(legend.position = "left",
          plot.title    = element_text(face = "bold", hjust = 0.5, size = 16),
          plot.subtitle = element_text(hjust = 0.5, color = "gray40", size = 11))
}

#Function to plot density plots of exit velocities for player and league 
plot_ev_density <- function(data, player_name, league_data = data) {
  
  #League dataframe
  league_df <- league_data %>%
    filter(PitchCall == "InPlay", !is.na(ExitSpeed)) %>%
    transmute(ExitSpeed, grp = "League")
  
  #Player dataframe
  player_df <- data %>%
    filter(Batter == player_name, PitchCall == "InPlay", !is.na(ExitSpeed)) %>%
    transmute(ExitSpeed, grp = "Player")
  
  #Guard for if player does not have enough batted balls for the plot to be rendered after a filter (or in general)
  if (nrow(player_df) == 0) {
    return(
      ggplot() + theme_void() +
        annotate("text", x = 0, y = 0, label = "No batted balls match the current filters.",
                 size = 5, color = "gray50")
    )
  }
  
  #Binded rows
  df <- bind_rows(league_df, player_df) %>%
    mutate(grp = factor(grp, levels = c("League", "Player")))
  
  #Means and maxes
  lg_mean <- mean(league_df$ExitSpeed)
  pl_mean <- mean(player_df$ExitSpeed)
  pl_max <- max(player_df$ExitSpeed)
  
  #Plot label df
  labels <- tibble(
    x   = c(pl_mean, pl_max),
    y   = c(.035, .0275),
    lab = c(paste0("Player Mean: ",  round(pl_mean, 1)),
            paste0("Player Max: ",  round(pl_max, 1))),
    col = c("#F25B00", "red"))
  
  #Density plot data viz
  ggplot(df, aes(x = ExitSpeed, fill = grp, color = grp)) +
    geom_density(alpha = 0.55, linewidth = 0.6) +
    geom_vline(xintercept = lg_mean, color = "grey45",  linetype = "dashed", linewidth = 0.5) +
    geom_vline(xintercept = pl_mean, color = "#C24600", linetype = "dashed", linewidth = 0.5) +
    geom_vline(xintercept = pl_max, color = "red", linetype = "dashed", linewidth = 0.5) +
    geom_label(data = labels, aes(x = x, y = y, label = lab),
               color = "white", size = 2.7, fill = labels$col,
               alpha = 1, label.size = 0, fontface = "plain") +
    scale_fill_manual(values = c(League = "grey70", Player = "#F25B00"),
                      labels = c("League", player_name), name = NULL) +
    scale_color_manual(values = c(League = "grey55", Player = "#C24600"), guide = "none") +
    coord_cartesian(xlim = c(40, 120)) +
    labs(title = player_name,
         subtitle = paste0("Exit Velocity vs League  ·  ",
                           nrow(player_df), " batted balls  ·  ",
                           "Player Average ",
                           round(pl_mean, 1), " vs ",
                           "League Average ",
                           round(lg_mean, 1), " mph"),
         x = "Exit velocity (mph)", y = "Density") +
    theme_minimal(base_size = 13) +
    theme(plot.title       = element_text(face = "bold", hjust = 0.5),
          plot.subtitle    = element_text(hjust = 0.5, color = "gray40", size = 11),
          legend.position  = "top",
          panel.grid.minor = element_blank())
}

#Function that creates an expected stats table
xstats_table <- function(data, player_name, min_pa = 30, k = 1, league_data = data) {
  
  #Specify colors 
  orange <- "#F25B00"; harbor_blue <- "#164EA7"; navy <- "#002855"
  low_value_color <- "#2166ac"; high_value_color <- "#b2182b"
  
  #every hitter's actual + expected stats aggregation
  stats_per_hitter <- league_data %>%
    mutate(
      expected_hits        = prob_1 + prob_2 + prob_3 + prob_4,
      expected_total_bases = 1 * prob_1 + 2 * prob_2 + 3 * prob_3 + 4 * prob_4
    ) %>%
    group_by(Batter) %>%
    summarise(
      at_bats                  = sum(is_at_bat,            na.rm = TRUE),
      plate_appearances        = sum(is_plate_appearance,  na.rm = TRUE),
      batting_average          = sum(is_hit,               na.rm = TRUE) / at_bats,
      slugging                 = sum(slg,                  na.rm = TRUE) / at_bats,
      woba                     = sum(woba,                 na.rm = TRUE) / plate_appearances,
      expected_batting_average = sum(expected_hits,        na.rm = TRUE) / at_bats,
      expected_slugging        = sum(expected_total_bases, na.rm = TRUE) / at_bats,
      expected_woba            = sum(xwOBA,                na.rm = TRUE) / plate_appearances,
      .groups = "drop"
    )
  
  #Filter for qualified hitters 
  qualified_hitters <- stats_per_hitter %>% filter(plate_appearances >= min_pa)
  
  #Player's own (filtered) numbers — aggregated from `data`, not league_data
  player_only <- data %>%
    mutate(
      expected_hits        = prob_1 + prob_2 + prob_3 + prob_4,
      expected_total_bases = 1 * prob_1 + 2 * prob_2 + 3 * prob_3 + 4 * prob_4
    ) %>%
    group_by(Batter) %>%
    summarise(
      at_bats                  = sum(is_at_bat,            na.rm = TRUE),
      plate_appearances        = sum(is_plate_appearance,  na.rm = TRUE),
      batting_average          = sum(is_hit,               na.rm = TRUE) / at_bats,
      slugging                 = sum(slg,                  na.rm = TRUE) / at_bats,
      woba                     = sum(woba,                 na.rm = TRUE) / plate_appearances,
      expected_batting_average = sum(expected_hits,        na.rm = TRUE) / at_bats,
      expected_slugging        = sum(expected_total_bases, na.rm = TRUE) / at_bats,
      expected_woba            = sum(xwOBA,                na.rm = TRUE) / plate_appearances,
      .groups = "drop"
    )
  
  player_stats <- player_only %>% filter(Batter == player_name)
  
  
  #Guard against the case where filtering creates a dataframe with no batted balls
  if (nrow(player_stats) == 0 || is.na(player_stats$at_bats) || player_stats$at_bats == 0) {
    return(
      data.frame(Message = "No at-bats match the current filters.") %>%
        gt() %>% gt_theme_espn() %>%
        tab_options(heading.align = "center", column_labels.hidden = TRUE) %>%
        tab_style(cell_text(color = "#6B7280", style = "italic", align = "center"),
                  cells_body())
    )
  }
  
  #league mean/sd for each stat, split by Expected vs Actual baseline
  baselines <- list(
    Expected = list(
      BA   = c(mean(qualified_hitters$expected_batting_average), sd(qualified_hitters$expected_batting_average)),
      SLG  = c(mean(qualified_hitters$expected_slugging),        sd(qualified_hitters$expected_slugging)),
      wOBA = c(mean(qualified_hitters$expected_woba),            sd(qualified_hitters$expected_woba))
    ),
    Actual = list(
      BA   = c(mean(qualified_hitters$batting_average), sd(qualified_hitters$batting_average)),
      SLG  = c(mean(qualified_hitters$slugging),        sd(qualified_hitters$slugging)),
      wOBA = c(mean(qualified_hitters$woba),            sd(qualified_hitters$woba))
    )
  )
  
  #Table for display
  display_table <- tibble(
    Metric = c("Actual", "Expected", "Difference"),
    BA   = c(player_stats$batting_average, player_stats$expected_batting_average,
             player_stats$batting_average - player_stats$expected_batting_average),
    SLG  = c(player_stats$slugging, player_stats$expected_slugging,
             player_stats$slugging - player_stats$expected_slugging),
    wOBA = c(player_stats$woba, player_stats$expected_woba,
             player_stats$woba - player_stats$expected_woba)
  )
  
  #Color gradient
  diverging_fill_color <- function(value, baseline_mean, baseline_sd) {
    lower_bound   <- baseline_mean - k * baseline_sd
    upper_bound   <- baseline_mean + k * baseline_sd
    clamped_value <- min(max(value, lower_bound), upper_bound)
    scales::col_numeric(c(low_value_color, "white", high_value_color),
                        domain = c(lower_bound, upper_bound))(clamped_value)
  }
  
  #Fixing text for visibility purposes
  contrasting_text_color <- function(fill_hex) {
    rgb_values <- grDevices::col2rgb(fill_hex)
    luminance  <- (0.299 * rgb_values[1] + 0.587 * rgb_values[2] + 0.114 * rgb_values[3]) / 255
    if (luminance < 0.5) "white" else navy
  }
  
  #Harbor Hawks theme
  gt_table <- display_table %>% gt() %>%
    gt_theme_espn() %>%
    tab_header(title = paste0("Expected vs Actual — ", player_name)) %>%
    tab_options(heading.align = "center", data_row.padding = px(10)) %>%
    fmt_number(columns = c(BA, SLG, wOBA), decimals = 3) %>%
    tab_style(cell_text(color = navy), cells_body()) %>%
    tab_style(list(cell_fill(color = harbor_blue), cell_text(color = "white", weight = "bold")),
              cells_column_labels()) %>%
    tab_style(cell_text(color = harbor_blue, size = px(22), weight = "bold"), cells_title("title")) %>%
    tab_style(cell_borders(sides = c("top","bottom","left","right"), color = navy, weight = px(.5)),
              cells_body()) %>%
    tab_style(cell_borders(sides = "right", color = orange, weight = px(1)), cells_body(columns = "Metric")) %>%
    tab_style(cell_borders(sides = "right", color = orange, weight = px(1)), cells_column_labels(columns = "Metric")) %>%
    tab_style(cell_text(weight = "bold"), cells_body(columns = Metric))
  
  #conditionally format the Expected (row 1) and Actual (row 2) rows
  row_index <- c(Actual = 1, Expected = 2)
  for (row_label in c("Actual", "Expected")) {
    for (metric_column in c("BA", "SLG", "wOBA")) {
      baseline   <- baselines[[row_label]][[metric_column]]
      fill_color <- diverging_fill_color(display_table[[metric_column]][row_index[[row_label]]],
                                         baseline[1], baseline[2])
      gt_table <- gt_table %>%
        tab_style(list(cell_fill(color = fill_color), cell_text(color = contrasting_text_color(fill_color))),
                  cells_body(columns = all_of(metric_column), rows = row_index[[row_label]]))
    }
  }
  
  #Difference row (row 3): gray + italic
  gt_table <- gt_table %>%
    tab_style(list(cell_fill(color = "#f0f0f0"), cell_text(style = "italic", color = navy)),
              cells_body(rows = 3))
  
  gt_table
}

#function which creates batted ball profile table
batted_ball_table <- function(data, player_name, min_bb = 30, league_data = data) {
  
  #Specify colors 
  orange <- "#F25B00"; harbor_blue <- "#164EA7"; navy <- "#002855"
  
  #Main aggregation
  rates_per_hitter <- league_data %>%
    filter(PitchCall == "InPlay") %>%
    mutate(
      spray_zone = case_when(
        abs(Bearing) <= 15                     ~ "Center",
        BatterSide == "Right" & Bearing < -15  ~ "Pull",
        BatterSide == "Right" & Bearing >  15  ~ "Oppo",
        BatterSide == "Left"  & Bearing >  15  ~ "Pull",
        BatterSide == "Left"  & Bearing < -15  ~ "Oppo",
        TRUE ~ NA_character_
      )
    ) %>%
    group_by(Batter) %>%
    summarise(
      batted_balls     = n(),
      ground_ball_rate = mean(Angle <  10,                na.rm = TRUE),
      line_drive_rate  = mean(Angle >= 10 & Angle < 25,   na.rm = TRUE),
      fly_ball_rate    = mean(Angle >= 25,                na.rm = TRUE),
      sweet_spot_rate  = mean(Angle >= 8  & Angle <= 32,  na.rm = TRUE),
      pull_rate        = mean(spray_zone == "Pull",   na.rm = TRUE),
      center_rate      = mean(spray_zone == "Center", na.rm = TRUE),
      oppo_rate        = mean(spray_zone == "Oppo",   na.rm = TRUE),
      hard_hit_rate    = mean(ExitSpeed >= 95,        na.rm = TRUE),
      .groups = "drop"
    )
  
  #Player's own (filtered) rates — from `data`, not league_data
  player_rates <- data %>%
    filter(PitchCall == "InPlay") %>%
    mutate(
      spray_zone = case_when(
        abs(Bearing) <= 15                     ~ "Center",
        BatterSide == "Right" & Bearing < -15  ~ "Pull",
        BatterSide == "Right" & Bearing >  15  ~ "Oppo",
        BatterSide == "Left"  & Bearing >  15  ~ "Pull",
        BatterSide == "Left"  & Bearing < -15  ~ "Oppo",
        TRUE ~ NA_character_
      )
    ) %>%
    group_by(Batter) %>%
    summarise(
      batted_balls     = n(),
      ground_ball_rate = mean(Angle <  10,                na.rm = TRUE),
      line_drive_rate  = mean(Angle >= 10 & Angle < 25,   na.rm = TRUE),
      fly_ball_rate    = mean(Angle >= 25,                na.rm = TRUE),
      sweet_spot_rate  = mean(Angle >= 8  & Angle <= 32,  na.rm = TRUE),
      pull_rate        = mean(spray_zone == "Pull",   na.rm = TRUE),
      center_rate      = mean(spray_zone == "Center", na.rm = TRUE),
      oppo_rate        = mean(spray_zone == "Oppo",   na.rm = TRUE),
      hard_hit_rate    = mean(ExitSpeed >= 95,        na.rm = TRUE),
      .groups = "drop"
    )
  
  #Specify rate columns
  rate_columns <- c("ground_ball_rate","line_drive_rate","fly_ball_rate","sweet_spot_rate",
                    "pull_rate","center_rate","oppo_rate","hard_hit_rate")
  
  #Selects player row
  player_row <- player_rates %>% filter(Batter == player_name) %>% select(all_of(rate_columns))
  
  #Guard in case a dataframe produces no batted balls because of filters
  if (nrow(player_row) == 0) {
    return(
      data.frame(Message = "No batted balls match the current filters.") %>%
        gt() %>% gt_theme_espn() %>%
        tab_options(heading.align = "center", column_labels.hidden = TRUE) %>%
        tab_style(cell_text(color = "#6B7280", style = "italic", align = "center"),
                  cells_body())
    )
  }
  
  #Creates row of league averages
  qualified_hitters <- rates_per_hitter %>% filter(batted_balls >= min_bb)
  league_row <- qualified_hitters %>%
    summarise(across(all_of(rate_columns), ~ mean(.x, na.rm = TRUE)))
  
  #Binds player and league rows
  display_table <- bind_rows(
    mutate(player_row, Metric = player_name),
    mutate(league_row, Metric = "Lg. Avg.")
  ) %>% relocate(Metric)
  
  #league mean/sd for the two heat-mapped columns
  highlight_columns <- c("sweet_spot_rate", "hard_hit_rate")
  baselines <- lapply(highlight_columns, function(column) {
    c(mean(qualified_hitters[[column]], na.rm = TRUE), sd(qualified_hitters[[column]], na.rm = TRUE))
  })
  names(baselines) <- highlight_columns
  
  #Specifies color gradient
  diverging_fill_color <- function(value, baseline_mean, baseline_sd) {
    lower_bound   <- baseline_mean - baseline_sd
    upper_bound   <- baseline_mean + baseline_sd
    clamped_value <- min(max(value, lower_bound), upper_bound)
    scales::col_numeric(c("#2166ac", "white", "#b2182b"),
                        domain = c(lower_bound, upper_bound))(clamped_value)
  }
  
  #fixes text maniually for darker cells
  contrasting_text_color <- function(fill_hex) {
    rgb_values <- grDevices::col2rgb(fill_hex)
    luminance  <- (0.299 * rgb_values[1] + 0.587 * rgb_values[2] + 0.114 * rgb_values[3]) / 255
    if (luminance < 0.5) "white" else navy
  }
  
  #Creates table
  gt_table <- display_table %>% gt() %>%
    gt_theme_espn() %>%
    tab_header(title = paste0("Batted-Ball Profile — ", player_name)) %>%
    tab_options(heading.align = "center", data_row.padding = px(10)) %>%
    cols_label(
      Metric = "",
      ground_ball_rate = "GB%", line_drive_rate = "LD%", fly_ball_rate = "FB%",
      sweet_spot_rate  = "Sweet Spot%",
      pull_rate = "Pull%", center_rate = "Center%", oppo_rate = "Oppo%",
      hard_hit_rate = "HH%"
    ) %>%
    fmt_percent(columns = all_of(rate_columns), decimals = 1) %>%
    tab_style(cell_text(color = navy), cells_body()) %>%
    tab_style(list(cell_fill(color = harbor_blue), cell_text(color = "white", weight = "bold")),
              cells_column_labels()) %>%
    tab_style(cell_text(color = harbor_blue, size = px(22), weight = "bold"), cells_title("title")) %>%
    tab_style(cell_borders(sides = c("top","bottom","left","right"), color = navy, weight = px(.5)),
              cells_body()) %>%
    tab_style(cell_borders(sides = "right", color = orange, weight = px(1)),
              cells_body(columns = c(Metric, sweet_spot_rate, oppo_rate))) %>%
    tab_style(cell_borders(sides = "right", color = orange, weight = px(1)),
              cells_column_labels(columns = c(Metric, sweet_spot_rate, oppo_rate))) %>%
    tab_style(cell_text(weight = "bold"), cells_body(columns = Metric))
  
  #heat-map Sweet Spot% and HH% on the player row only
  for (highlight_column in highlight_columns) {
    baseline   <- baselines[[highlight_column]]
    fill_color <- diverging_fill_color(display_table[[highlight_column]][1], baseline[1], baseline[2])
    gt_table <- gt_table %>%
      tab_style(list(cell_fill(color = fill_color), cell_text(color = contrasting_text_color(fill_color))),
                cells_body(columns = all_of(highlight_column), rows = 1))
  }
  
  #league-average row: gray + italic (applied last so it stays muted)
  gt_table %>%
    tab_style(list(cell_fill(color = "#f0f0f0"), cell_text(style = "italic", color = navy)),
              cells_body(rows = 2))
}



#Funciton that creates an xwOBA heatmap
xwoba_heatmap <- function(data, batter_name) {
  
  bandwidth      <- 4.5     # smoothing width, in inches
  density_cutoff <- 0.16   # hide areas with too little data
  
  #Filter for batted balls
  batted_balls <- data %>%
    filter(Batter == batter_name,
           !is.na(PlateLocSide), !is.na(PlateLocHeight), !is.na(xwOBA))
  
  #fail safe for not large enough sample
  if (nrow(batted_balls) < 10)
    return(ggplot() + theme_void() +
             annotate("text", x = 0, y = 0, label = "Not enough batted balls",
                      size = 5, color = "gray50"))
  
  #Labels for inside/outside for batter handedness
  batter_sides    <- batted_balls$BatterSide[!is.na(batted_balls$BatterSide)]
  is_lefty        <- length(batter_sides) > 0 &&
    names(sort(table(batter_sides), decreasing = TRUE))[1] == "Left"
  inside_label_x  <- if (is_lefty) -10 else  10
  outside_label_x <- if (is_lefty)  10 else -10
  
  #Vectors for metrics
  plate_side   <- batted_balls$PlateLocSide
  plate_height <- batted_balls$PlateLocHeight
  metric_value <- batted_balls$xwOBA
  
  #Create expand grid for strike zone and beyond
  surface_grid <- expand.grid(
    PlateLocSide   = seq(-16, 16, length.out = 150),
    PlateLocHeight = seq( 12, 48, length.out = 150)
  )
  
  #kernel-weighted average xwOBA at each grid point
  squared_distance <- outer(surface_grid$PlateLocSide,   plate_side,   `-`)^2 +
    outer(surface_grid$PlateLocHeight, plate_height, `-`)^2
  kernel_weights   <- exp(-squared_distance / (2 * bandwidth^2))
  surface_grid$smoothed_value <- as.vector(kernel_weights %*% metric_value) /
    rowSums(kernel_weights)
  
  #fade low-data areas out into blobs
  relative_density       <- scales::rescale(rowSums(kernel_weights))
  surface_grid$opacity   <- relative_density^2
  surface_grid$opacity[relative_density < density_cutoff] <- 0
  
  #Home plate vector
  home_plate <- data.frame(
    x = c(-8.5, 8.5, 8.5, 0, -8.5),
    y = c(   0,   0,   2, 4,    2)
  )
  
  #Viz
  ggplot(surface_grid, aes(PlateLocSide, PlateLocHeight)) +
    geom_raster(aes(fill = smoothed_value, alpha = opacity), interpolate = TRUE) +
    scale_fill_gradientn(
      colors = c("#2166AC", "#2166AC", "#8856A7", "#B2182B", "#B2182B"),
      values = c(0, 0.33, 0.4545, 0.58, 1),
      limits = c(0.220, 0.440), oob = scales::squish,
      breaks = c(0.220, 0.320, 0.440), labels = c(".220", ".320", ".440"),
      name = NULL) +
    scale_alpha_identity(guide = "none") +
    annotate("rect", xmin = -10, xmax = 10, ymin = 18, ymax = 42,
             fill = NA, color = "black", linewidth = 1) +
    geom_polygon(data = home_plate, aes(x, y), fill = "white",
                 color = "black", linewidth = 0.6, inherit.aes = FALSE) +
    coord_equal(xlim = c(-16, 16), ylim = c(-8, 48), expand = FALSE) +
    labs(title = paste0(batter_name, "  ·  xwOBA")) +
    guides(fill = guide_colorbar(title = "xwOBA", title.position = "top",
                                 direction = "horizontal", barwidth = 12,
                                 barheight = 0.6, ticks = FALSE)) +
    annotate("text", x = inside_label_x,  y = 13, label = "Inside",
             fontface = "italic", color = "gray35", size = 3.2) +
    annotate("text", x = outside_label_x, y = 13, label = "Outside",
             fontface = "italic", color = "gray35", size = 3.2) +
    theme_void() +
    theme(plot.title      = element_text(hjust = 0.5, face = "bold", size = 15),
          legend.position = "top",
          legend.title    = element_text(hjust = 0.5, face = "bold", size = 11),
          plot.background = element_rect(fill = "white", color = NA))
}


#Function that creates heatmap for exit velocities
ev_heatmap <- function(data, batter_name) {
  
  
  bandwidth      <- 3.5 #Smoothing Width
  density_cutoff <- 0.16 #Data outreach
  
  #Filter for batted balls
  batted_balls <- data %>%
    filter(Batter == batter_name,
           !is.na(PlateLocSide), !is.na(PlateLocHeight), !is.na(ExitSpeed))
  
  #failsafe in case not enough data to estimate heatzones
  if (nrow(batted_balls) < 10)
    return(ggplot() + theme_void() +
             annotate("text", x = 0, y = 0, label = "Not enough batted balls",
                      size = 5, color = "gray50"))
  
  #Inside/outside label generators per batter handedness
  batter_sides    <- batted_balls$BatterSide[!is.na(batted_balls$BatterSide)]
  is_lefty        <- length(batter_sides) > 0 &&
    names(sort(table(batter_sides), decreasing = TRUE))[1] == "Left"
  inside_label_x  <- if (is_lefty) -10 else  10
  outside_label_x <- if (is_lefty)  10 else -10
  
  #Vectors for metrics
  plate_side   <- batted_balls$PlateLocSide
  plate_height <- batted_balls$PlateLocHeight
  metric_value <- batted_balls$ExitSpeed
  
  #Expanded grid for surface of visual
  surface_grid <- expand.grid(
    PlateLocSide   = seq(-16, 16, length.out = 150),
    PlateLocHeight = seq( 12, 48, length.out = 150)
  )
  
  #kernel-weighted average exit velocity at each grid point
  squared_distance <- outer(surface_grid$PlateLocSide,   plate_side,   `-`)^2 +
    outer(surface_grid$PlateLocHeight, plate_height, `-`)^2
  kernel_weights   <- exp(-squared_distance / (2 * bandwidth^2))
  surface_grid$smoothed_value <- as.vector(kernel_weights %*% metric_value) /
    rowSums(kernel_weights)
  
  relative_density       <- scales::rescale(rowSums(kernel_weights))
  surface_grid$opacity   <- relative_density^2
  surface_grid$opacity[relative_density < density_cutoff] <- 0
  
  #Home plate vector
  home_plate <- data.frame(
    x = c(-8.5, 8.5, 8.5, 0, -8.5),
    y = c(   0,   0,   2, 4,    2)
  )
  
  #Viz
  ggplot(surface_grid, aes(PlateLocSide, PlateLocHeight)) +
    geom_raster(aes(fill = smoothed_value, alpha = opacity), interpolate = TRUE) +
    scale_fill_gradientn(
      colors = c("#2166AC", "#2166AC", "#8856A7", "#B2182B", "#B2182B"),
      values = c(0, 0.41, 0.5, 0.59, 1),
      limits = c(59, 105), oob = scales::squish,
      breaks = c(59, 82, 105), labels = c("60", "82", "105"),
      name = NULL) +
    scale_alpha_identity(guide = "none") +
    annotate("rect", xmin = -10, xmax = 10, ymin = 18, ymax = 42,
             fill = NA, color = "black", linewidth = 1) +
    geom_polygon(data = home_plate, aes(x, y), fill = "white",
                 color = "black", linewidth = 0.6, inherit.aes = FALSE) +
    coord_equal(xlim = c(-16, 16), ylim = c(-8, 48), expand = FALSE) +
    labs(title = paste0(batter_name, "  ·  Exit Velocity")) +
    guides(fill = guide_colorbar(title = "Exit Velo", title.position = "top",
                                 direction = "horizontal", barwidth = 12,
                                 barheight = 0.6, ticks = FALSE)) +
    annotate("text", x = inside_label_x,  y = 13, label = "Inside",
             fontface = "italic", color = "gray35", size = 3.2) +
    annotate("text", x = outside_label_x, y = 13, label = "Outside",
             fontface = "italic", color = "gray35", size = 3.2) +
    theme_void() +
    theme(plot.title      = element_text(hjust = 0.5, face = "bold", size = 15),
          legend.position = "top",
          legend.title    = element_text(hjust = 0.5, face = "bold", size = 11),
          plot.background = element_rect(fill = "white", color = NA))
}           

#STRENGTH OF PITCHING TAB FUNCTIONS=======================================================================================

#Strength of Pitching columns
SOP_COLS <- c(
  "total_above_exp_rv", "mean_above_exp_rv",
  "total_above_exp_rv100", "mean_above_exp_rv100", "schedule_effect_rv",
  "total_above_exp_xw", "mean_above_exp_xw",
  "total_above_exp_xw100", "mean_above_exp_xw100", "schedule_effect_xw"
)

sop_data <- sop_data %>%
  mutate(mean_above_exp_rv = -mean_above_exp_rv,
         mean_above_exp_rv100 = -mean_above_exp_rv100)

#Strength of pithching columns means and standard deviations for 100 level stats
SOP_MEAN <- vapply(SOP_COLS, function(cc) mean(sop_data[[cc]], na.rm = TRUE), numeric(1))
SOP_SD   <- vapply(SOP_COLS, function(cc) sd(sop_data[[cc]],   na.rm = TRUE), numeric(1))

#GGplot themes
base_theme <- theme_minimal(base_size = 13) +
  theme(
    plot.title       = element_text(face = "bold", size = 15),
    plot.subtitle    = element_text(color = "grey40", margin = margin(b = 8)),
    panel.grid.minor = element_blank(),
    panel.grid.major = element_line(color = "grey92"),
    axis.title       = element_text(color = "grey30"),
    plot.margin      = margin(12, 16, 30, 12)
  )
accent <- "#164EA7"

# Shift function visualizations 
batter_shift_plot <- function(name, metric) {
  
  #Labels
  x_lab  <- if (metric == "pitcher_pitchingplus") "Pitcher Pitching+" else "Pitching+"
  curves <- if (metric == "pitcher_pitchingplus") CURVES_pitcher else CURVES_pitch
  
  #Choose pre-computed curves
  curve <- curves %>% filter(Batter == name)
  if (nrow(curve) == 0) stop("No precomputed curve for ", name, " (", metric, ")")
  
  #GGplot viz
  ggplot(curve, aes(q, difference)) +
    geom_hline(yintercept = 0, linetype = 2, color = "black") +
    geom_line(color = accent, linewidth = 1) +
    geom_point(shape = 21, size = 2.6, stroke = 0.4, fill = "#F25B00", color = "white", alpha = 0.85) +
    annotate("segment", x = .15, xend = .85, y = -Inf, yend = -Inf,
             arrow = arrow(ends = "both", length = unit(.10, "in")), color = "black") +
    annotate("text", x = .15, y = -Inf, label = "Weaker Pitching",   hjust = 0, vjust = 2.4, size = 2.6, color = "black") +
    annotate("text", x = .85, y = -Inf, label = "Stronger Pitching", hjust = 1, vjust = 2.4, size = 2.6, color = "black") +
    labs(title = name,
         subtitle = paste0(x_lab, " Pitch Distribution Comparison to NCAA D1 by Percentiles  |  n = ", unique(curve$n)),
         x = "Quantile faced (Batter Distribution)",
         y = "Strength of Pitching Seen by Distributional Percentile") +
    coord_cartesian(ylim = c(min(c(-1.5, min(curve$difference))), max(c(1.5, max(curve$difference)))), clip = "off") +
    base_theme
}

# function to create viz for league averages vs player expected GAM curves for RV
batter_per_pitch_plot <- function(name, data, bin_width = 2.5) {
  
  #Bin data for efficiency, calculate RV per bin (negated because mean_DRE is relative to pitchers)
  binned <- data %>% filter(Batter == name) %>%
    mutate(pp_bin = floor(pitching_plus / bin_width) * bin_width) %>%
    group_by(pp_bin) %>%
    summarize(RV = -mean(mean_DRE, na.rm = TRUE), n = n(), .groups = "drop") %>%
    filter(!is.na(pp_bin), n >= 5)
  
  #Viz
  ggplot(binned, aes(pp_bin, RV)) +
    geom_hline(yintercept = 0, linewidth = 0.4, color = "grey75") +
    geom_vline(xintercept = pp_mean <- mean(data$pitching_plus, na.rm = TRUE), linetype = "dotted",
               color = "red", linewidth = 0.7) +
    annotate("text", x = pp_mean <- mean(data$pitching_plus, na.rm = TRUE), y = 0.97,
             label = paste0("League Mean = 99.14"),
             color = "red", size = 3.4, hjust = -0.05, vjust = 1) +
    geom_line(data = pop_rv, aes(pitching_plus, RV), color = "grey55", linewidth = 1) +
    geom_point(shape = 21, size = 2.6, stroke = 0.4, fill = accent, color = "white", alpha = 0.85) +
    geom_smooth(method = "gam", formula = y ~ s(x), method.args = list(sp = 0.01), color = accent, fill = accent, alpha = 0.15, linewidth = 1) +
    scale_x_continuous(breaks = seq(80, 120, 5)) +
    scale_y_continuous(labels = function(x) sprintf("%+.2f", x)) +
    coord_cartesian(ylim = c(-.35, .35),
                    xlim = c(min(binned$pp_bin, na.rm = TRUE), max(binned$pp_bin, na.rm = TRUE))) +
    labs(title = name, subtitle = "RV by Pitching+", x = "Pitching+", y = "RV") +
    base_theme
}

# function to create viz for league averages vs player expected GAM curves for xwOBA
batter_per_pitcher_plot <- function(name, data, bin_width = 0.25) {
  
  #Calculate league average pitching_plus for pitchers in the aggregate and join it on to the main data
  pitcher_q <- data %>% group_by(Pitcher) %>%
    summarize(pp_x = mean(pitching_plus, na.rm = TRUE), .groups = "drop")
  data <- data %>% left_join(pitcher_q, by = "Pitcher")

  #Bin data for efficiency, calculate xwOBA per bin 
  binned <- data %>% filter(Batter == name) %>%
    mutate(pp_bin = floor(pp_x / bin_width) * bin_width) %>%
    group_by(pp_bin) %>%
    summarize(xwOBA = mean(xwOBA, na.rm = TRUE), RV = -mean(mean_DRE, na.rm = TRUE),
              n = n(), .groups = "drop") %>%
    filter(!is.na(pp_bin), n >= 5)
  
  #Viz
  ggplot(binned, aes(pp_bin, xwOBA)) +
    geom_hline(yintercept = 0, linewidth = 0.4, color = "grey75") +
    geom_vline(xintercept = pp_mean <- mean(data$pitcher_pitchingplus, na.rm = TRUE), linetype = "dotted",
               color = "red", linewidth = 0.7) +
    annotate("text", x = pp_mean <- mean(data$pitcher_pitchingplus, na.rm = TRUE), y = 0.15,
             label = sprintf("league mean = %.1f", pp_mean <- round(mean(data$pitcher_pitchingplus, na.rm = TRUE), 2)),
             color = "red", size = 3.4, hjust = -0.05, vjust = 1) +
    geom_line(data = pop_xwoba, aes(pitcher_pitchingplus, xwOBA),
              color = "grey55", linewidth = 1) +
    geom_point(shape = 21, size = 2.6, stroke = 0.4,
               fill = accent, color = "white", alpha = 0.85) +
    geom_smooth(method = "gam", formula = y ~ s(x), method.args = list(sp = 0.01),
                color = accent, fill = accent, alpha = 0.15, linewidth = 1) +
    scale_x_continuous(breaks = seq(95, 105, 1)) +
    scale_y_continuous(labels = function(x) sprintf("%.2f", x)) +
    coord_cartesian(ylim = c(0, 1),
                    xlim = c(min(binned$pp_bin, na.rm = TRUE),
                             max(binned$pp_bin, na.rm = TRUE))) +
    labs(title = name, subtitle = "xwOBA by Pitcher Pitching+ (aggregate)",
         x = "Pitcher Pitching+ (aggregate)", y = "xwOBA") +
    base_theme
}

# Fallback plot when an external object is missing or a player has no curve
sop_missing_plot <- function(msg) {
  ggplot() + theme_void() +
    annotate("text", x = 0, y = 0, label = msg, size = 5, color = "gray50")
}

# Function to create a two-row GT table: row 1 = raw stats, row 2 = each stat scaled to mean 100 / SD 10
sop_table <- function(player_name, family = c("rv", "xw")) {

  #Set function relative to xwOBA or RV
  family <- match.arg(family)

  #Harbor hawks color scheme
  orange <- "#F25B00"; harbor_blue <- "#164EA7"; navy <- "#002855"

  #choose relevant RATE columns based on the chosen statistic
  # `reverse` = TRUE means higher raw value should scale BELOW 100.
  # Schedule effect is reversed: positive raw = easy schedule (helped them) -> should read < 100;
  # tough schedule (raw negative) -> > 100. The "above expected" metrics keep higher = better = >100.
  if (family == "rv") {
    cols    <- c("mean_above_exp_rv", "mean_above_exp_rv100", "schedule_effect_rv")
    labels  <- c("RV Above Exp / Pitch", "RV Above Exp / Pitch (vs. Top Pitching)", "Schedule Difficulty (RV)")
    dec     <- c(3, 3, 3)
    reverse <- c(FALSE, TRUE, FALSE)
    title   <- paste0("Strength of Pitching \u2014 Run Value \u2014 ", player_name)
  } else {
    cols    <- c("mean_above_exp_xw", "mean_above_exp_xw100", "schedule_effect_xw")
    labels  <- c("xwOBA Above Exp / PA", "xwOBA Above Exp / PA (vs. Top Pitching)", "Schedule Difficulty (xwOBA)")
    dec     <- c(3, 3, 3)
    reverse <- c(FALSE, FALSE, TRUE)
    title   <- paste0("Strength of Pitching \u2014 xwOBA \u2014 ", player_name)
  }

  #Filter for the batter
  prow <- sop_data[sop_data$Batter == player_name, , drop = FALSE]

  #failsafe for no data available
  if (nrow(prow) == 0 || all(is.na(unlist(prow[cols])))) {
    return(
      data.frame(Message = "No strength-of-pitching data for this player.") %>%
        gt() %>% gt_theme_espn() %>%
        tab_options(heading.align = "center", column_labels.hidden = TRUE) %>%
        tab_style(cell_text(color = "#6B7280", style = "italic", align = "center"),
                  cells_body())
    )
  }

  #Scale the values for the second row of the table.
  #reverse columns flip the z-score so higher raw -> below 100.
  raw_vals    <- as.numeric(prow[1, cols])
  z           <- (raw_vals - SOP_MEAN[cols]) / SOP_SD[cols]
  z           <- ifelse(reverse, -z, z)
  scaled_vals <- 100 + 10 * z

  #Extract raw values
  raw_chr    <- vapply(seq_along(cols), function(i)
    if (is.na(raw_vals[i])) "\u2014" else formatC(raw_vals[i], format = "f", digits = dec[i]),
    character(1))

  #Extract scaled values
  scaled_chr <- vapply(seq_along(cols), function(i)
    if (is.na(scaled_vals[i])) "\u2014" else formatC(round(scaled_vals[i]), format = "d"),
    character(1))

  #Display column labels
  disp <- tibble(Metric = c("Raw", "Scaled (100)"))
  for (i in seq_along(cols)) disp[[labels[i]]] <- c(raw_chr[i], scaled_chr[i])

  #Define color gradient (blue-white-red)
  fill_for <- function(v) {
    if (is.na(v)) return("white")
    scales::col_numeric(c("#3661ad", "white", "#d82029"),
                        domain = c(80, 120))(min(max(v, 80), 120))
  }

  #Convert hex to rgb
  text_for <- function(hex) {
    rgb <- grDevices::col2rgb(hex)
    lum <- (0.299 * rgb[1] + 0.587 * rgb[2] + 0.114 * rgb[3]) / 255
    if (lum < 0.5) "white" else navy
  }

  #Actual GT Table
  gt_tbl <- disp %>% gt() %>%
    gt_theme_espn() %>%
    tab_header(title = title) %>%
    tab_options(heading.align = "center", data_row.padding = px(10)) %>%
    tab_style(cell_text(color = navy), cells_body()) %>%
    tab_style(list(cell_fill(color = harbor_blue), cell_text(color = "white", weight = "bold")),
              cells_column_labels()) %>%
    tab_style(cell_text(color = harbor_blue, size = px(22), weight = "bold"), cells_title("title")) %>%
    tab_style(cell_borders(sides = c("top", "bottom", "left", "right"), color = navy, weight = px(.5)),
              cells_body()) %>%
    tab_style(cell_borders(sides = "right", color = orange, weight = px(1)), cells_body(columns = "Metric")) %>%
    tab_style(cell_borders(sides = "right", color = orange, weight = px(1)), cells_column_labels(columns = "Metric")) %>%
    tab_style(cell_text(weight = "bold"), cells_body(columns = Metric)) %>%
    tab_style(list(cell_fill(color = "#f0f0f0"), cell_text(style = "italic", color = navy)),
              cells_body(rows = 1))

  #Conditional formatting
  for (i in seq_along(cols)) {
    fc <- fill_for(scaled_vals[i])
    gt_tbl <- gt_tbl %>%
      tab_style(list(cell_fill(color = fc), cell_text(color = text_for(fc))),
                cells_body(columns = all_of(labels[i]), rows = 2))
  }

  #Output table
  gt_tbl
}

#scouting tab functions ===========================================

batter_aggregation <- function(data) {
  
  swing_calls <- c("StrikeSwinging", "InPlay", "FoulBallNotFieldable",
                   "FoulBallFieldable", "FoulBall")
  ball_calls  <- c("BallCalled", "BallinDirt", "BallIntentional", "AutomaticBall")
  
  pitch_level <- data %>%
    mutate(
      in_zone       = abs(PlateLocSide) <= 10 & PlateLocHeight >= 18 & PlateLocHeight <= 42,
      swing         = PitchCall %in% swing_calls,
      whiff         = PitchCall == "StrikeSwinging",
      contact       = swing & !whiff,
      called_strike = PitchCall == "StrikeCalled",
      strike_pitch  = !(PitchCall %in% c(ball_calls, "HitByPitch")),
      in_play       = PitchCall == "InPlay",
      expected_hits        = prob_1 + prob_2 + prob_3 + prob_4,
      expected_total_bases = 1 * prob_1 + 2 * prob_2 + 3 * prob_3 + 4 * prob_4,
      spray_zone = case_when(
        abs(Bearing) <= 15                     ~ "Center",
        BatterSide == "Right" & Bearing < -15  ~ "Pull",
        BatterSide == "Right" & Bearing >  15  ~ "Oppo",
        BatterSide == "Left"  & Bearing >  15  ~ "Pull",
        BatterSide == "Left"  & Bearing < -15  ~ "Oppo",
        TRUE ~ NA_character_
      )
    )
  
  counts <- pitch_level %>%
    group_by(Batter) %>%
    summarise(
      pitches           = n(),
      BatterTeamName  = dplyr::first(BatterTeamName),
      BatterLeague    = dplyr::first(BatterLeague),
      primary_position = dplyr::first(primary_position),
      BatterSide      = {
        tb <- sort(table(BatterSide), decreasing = TRUE)
        if (length(tb) == 0) NA_character_ else names(tb)[1]
      },
      plate_appearances = sum(is_plate_appearance, na.rm = TRUE),
      at_bats           = sum(is_at_bat,           na.rm = TRUE),
      
      #outcome counts
      hits               = sum(is_hit,                   na.rm = TRUE),
      total_bases        = sum(slg,                      na.rm = TRUE),
      expected_hits_sum  = sum(expected_hits,            na.rm = TRUE),
      expected_bases_sum = sum(expected_total_bases,     na.rm = TRUE),
      woba_sum           = sum(woba,                     na.rm = TRUE),
      xwoba_sum          = sum(xwOBA,                    na.rm = TRUE),
      walks              = sum(KorBB == "Walk",          na.rm = TRUE),
      strikeouts         = sum(KorBB == "Strikeout",     na.rm = TRUE),
      home_runs          = sum(PlayResult == "Home Run",  na.rm = TRUE),
      hit_by_pitch       = sum(PitchCall == "HitByPitch", na.rm = TRUE),
      sac_flies          = sum(PlayResult == "Sacrifice", na.rm = TRUE),
      
      #discipline counts
      pitches_in_zone     = sum(in_zone,  na.rm = TRUE),
      pitches_out_zone    = sum(!in_zone, na.rm = TRUE),
      swings              = sum(swing,    na.rm = TRUE),
      swings_in_zone      = sum(swing &  in_zone, na.rm = TRUE),
      swings_out_zone     = sum(swing & !in_zone, na.rm = TRUE),
      contact_total       = sum(contact,  na.rm = TRUE),
      contact_in_zone     = sum(contact &  in_zone, na.rm = TRUE),
      contact_out_zone    = sum(contact & !in_zone, na.rm = TRUE),
      whiffs              = sum(whiff,    na.rm = TRUE),
      called_strikes      = sum(called_strike, na.rm = TRUE),
      first_pitches       = sum(PitchofPA == 1, na.rm = TRUE),
      first_pitch_strikes = sum(PitchofPA == 1 & strike_pitch, na.rm = TRUE),
      
      #batted-ball aggregates
      batted_balls     = sum(in_play & !is.na(Angle), na.rm = TRUE),
      fly_balls        = sum(in_play & Angle >= 25,   na.rm = TRUE),
      exit_velo        = mean(ExitSpeed[in_play],   na.rm = TRUE),
      exit_velo_50     = median(ExitSpeed[in_play], na.rm = TRUE),
      exit_velo_90     = as.numeric(quantile(ExitSpeed[in_play], 0.90, na.rm = TRUE)),
      max_exit_velo    = suppressWarnings(max(ExitSpeed[in_play], na.rm = TRUE)),
      hard_hit_rate    = mean(ExitSpeed[in_play] >= 95, na.rm = TRUE),
      ground_ball_rate = mean(Angle[in_play] <  10, na.rm = TRUE),
      line_drive_rate  = mean(Angle[in_play] >= 10 & Angle[in_play] < 25, na.rm = TRUE),
      fly_ball_rate    = mean(Angle[in_play] >= 25, na.rm = TRUE),
      sweet_spot_rate  = mean(Angle[in_play] >= 8 & Angle[in_play] <= 32, na.rm = TRUE),
      pull_rate        = mean(spray_zone[in_play] == "Pull",   na.rm = TRUE),
      center_rate      = mean(spray_zone[in_play] == "Center", na.rm = TRUE),
      oppo_rate        = mean(spray_zone[in_play] == "Oppo",   na.rm = TRUE),
      pull_air_rate    = mean(spray_zone[in_play] == "Pull" & Angle[in_play] >= 10, na.rm = TRUE),
      .groups = "drop"
    )
  
  counts %>%
    mutate(
      max_exit_velo = ifelse(is.infinite(max_exit_velo), NA, max_exit_velo),
      
      batting_average    = hits / at_bats,
      expected_ba        = expected_hits_sum / at_bats,
      slugging           = total_bases / at_bats,
      expected_slugging  = expected_bases_sum / at_bats,
      on_base_percentage = (hits + walks + hit_by_pitch) /
        (at_bats + walks + hit_by_pitch + sac_flies),
      woba               = woba_sum  / plate_appearances,
      expected_woba      = xwoba_sum / plate_appearances,
      
      strikeout_rate  = strikeouts / plate_appearances,
      walk_rate       = walks      / plate_appearances,
      home_run_rate   = home_runs  / plate_appearances,
      hr_per_fly_ball = home_runs  / fly_balls,
      
      o_swing_rate         = swings_out_zone  / pitches_out_zone,
      z_swing_rate         = swings_in_zone   / pitches_in_zone,
      swing_rate           = swings           / pitches,
      o_contact_rate       = contact_out_zone / swings_out_zone,
      z_contact_rate       = contact_in_zone  / swings_in_zone,
      contact_rate         = contact_total    / swings,
      zone_rate            = pitches_in_zone   / pitches,
      first_strike_rate    = first_pitch_strikes / first_pitches,
      swinging_strike_rate = whiffs           / pitches,
      called_strike_rate   = called_strikes   / pitches,
      csw_rate             = (called_strikes + whiffs) / pitches,
      whiff_rate = whiffs / swings,
      
    ) %>%
    select(
      Batter, BatterTeamName, BatterLeague, primary_position, BatterSide,
      plate_appearances, at_bats, batted_balls, plate_appearances, at_bats, batted_balls,
      batting_average, expected_ba, slugging, expected_slugging,
      on_base_percentage, woba, expected_woba,
      hard_hit_rate, exit_velo, exit_velo_50, exit_velo_90, max_exit_velo,
      o_swing_rate, z_swing_rate, swing_rate, whiff_rate,
      o_contact_rate, z_contact_rate, contact_rate, zone_rate,
      first_strike_rate, swinging_strike_rate, called_strike_rate, csw_rate,
      ground_ball_rate, line_drive_rate, fly_ball_rate, sweet_spot_rate,
      pull_rate, center_rate, oppo_rate,
      strikeout_rate, walk_rate, home_run_rate, pull_air_rate, hr_per_fly_ball
    )
}                        



# Catcher framing tab functions -------------------------------------------

plot_catcher_zone_app <- function(catcher_name, catcher_team,
                                  model_pitches, total_rv,
                                  season_filter = "2026") {
  
  catcher_data <- framing_pitches %>%
    filter(Catcher == catcher_name, CatcherTeam == catcher_team)
  
  if (season_filter != "combined") {
    catcher_data <- catcher_data %>%
      filter(season == as.numeric(season_filter))
  }
  
  if (nrow(catcher_data) == 0) return(NULL)
  
  # Data is pre-aggregated — just sum across seasons if combined
  quad_summary <- catcher_data %>%
    group_by(quadrant) %>%
    summarise(
      n_pitches      = sum(n_pitches),
      runs_saved_adj = sum(runs_saved_adj),
      .groups        = "drop"
    )
  
  x_inner    <- ZONE_X
  x_outer    <- ZONE_X + 14
  z_lo       <- ZONE_YMIN
  z_hi       <- ZONE_YMAX
  z_outer_lo <- ZONE_YMIN - 10
  z_outer_hi <- ZONE_YMAX + 10
  shadow_w   <- x_outer - x_inner
  shadow_h   <- z_hi - z_lo
  corner_h   <- 10
  
  x_third  <- x_inner * 2 / 3
  x_mid_lo <- -x_inner / 3
  x_mid_hi <-  x_inner / 3
  z_third  <- (z_hi - z_lo) / 3
  z_bot_hi <- z_lo + z_third
  z_mid_lo <- z_lo + z_third
  z_mid_hi <- z_hi - z_third
  z_top_lo <- z_hi - z_third
  
  mid_x_in   <- -(x_inner + x_outer) / 2
  mid_x_out  <-  (x_inner + x_outer) / 2
  mid_x_mid  <- 0
  mid_z_mid  <- (z_lo + z_hi) / 2
  mid_z_up   <- z_hi + corner_h / 2
  mid_z_down <- z_lo - corner_h / 2
  
  x_col_1b  <- -(x_inner + x_inner / 3) / 2
  x_col_mid <- 0
  x_col_3b  <-  (x_inner + x_inner / 3) / 2
  z_row_top <- z_top_lo + z_third / 2
  z_row_mid <- z_mid_lo + z_third / 2
  z_row_bot <- z_lo     + z_third / 2
  
  inner_zones <- c("Heart", "Up", "Down", "Mid 1B", "Mid 3B",
                   "Up 1B", "Up 3B", "Down 1B", "Down 3B")
  
  quad_summary <- quad_summary %>%
    mutate(
      rv_label = case_when(
        runs_saved_adj >= 0 ~ paste0("+", round(runs_saved_adj, 1),
                                     ifelse(quadrant %in% inner_zones, "", " RV")),
        TRUE                ~ paste0(round(runs_saved_adj, 1),
                                     ifelse(quadrant %in% inner_zones, "", " RV"))
      )
    )
  
  quad_coords <- tibble(
    quadrant = c(
      "Up 1B Side",   "Up Shadow",   "Up 3B Side",
      "1B Side",                     "3B Side",
      "Down 1B Side", "Down Shadow", "Down 3B Side",
      "Up 1B",    "Up",     "Up 3B",
      "Mid 1B",   "Heart",  "Mid 3B",
      "Down 1B",  "Down",   "Down 3B"
    ),
    x_center = c(
      mid_x_in,   mid_x_mid,  mid_x_out,
      mid_x_in,               mid_x_out,
      mid_x_in,   mid_x_mid,  mid_x_out,
      x_col_1b,   x_col_mid,  x_col_3b,
      x_col_1b,   x_col_mid,  x_col_3b,
      x_col_1b,   x_col_mid,  x_col_3b
    ),
    y_center = c(
      mid_z_up,   mid_z_up,   mid_z_up,
      mid_z_mid,              mid_z_mid,
      mid_z_down, mid_z_down, mid_z_down,
      z_row_top,  z_row_top,  z_row_top,
      z_row_mid,  z_row_mid,  z_row_mid,
      z_row_bot,  z_row_bot,  z_row_bot
    ),
    cell_w = c(
      shadow_w,   x_inner*2,  shadow_w,
      shadow_w,               shadow_w,
      shadow_w,   x_inner*2,  shadow_w,
      x_third,    x_third,    x_third,
      x_third,    x_third,    x_third,
      x_third,    x_third,    x_third
    ),
    cell_h = c(
      corner_h,   corner_h,   corner_h,
      shadow_h,               shadow_h,
      corner_h,   corner_h,   corner_h,
      z_third,    z_third,    z_third,
      z_third,    z_third,    z_third,
      z_third,    z_third,    z_third
    )
  )
  
  plot_data <- quad_coords %>%
    left_join(quad_summary, by = "quadrant")
  
  rv_max <- max(abs(plot_data$runs_saved_adj), na.rm = TRUE)
  rv_lim <- max(rv_max, 1)
  
  ggplot() +
    geom_tile(
      data = plot_data,
      aes(x = x_center, y = y_center,
          width = cell_w, height = cell_h,
          fill = runs_saved_adj),
      color = "gray80", linewidth = 0.6
    ) +
    annotate("rect",
             xmin = -ZONE_X, xmax = ZONE_X,
             ymin = ZONE_YMIN, ymax = ZONE_YMAX,
             fill = NA, color = "black", linewidth = 2
    ) +
    annotate("segment", x = -x_inner, xend = x_inner,
             y = z_bot_hi, yend = z_bot_hi,
             color = "black", linewidth = 0.8) +
    annotate("segment", x = -x_inner, xend = x_inner,
             y = z_mid_hi, yend = z_mid_hi,
             color = "black", linewidth = 0.8) +
    annotate("segment", x = -x_inner/3, xend = -x_inner/3,
             y = z_lo, yend = z_hi,
             color = "black", linewidth = 0.8) +
    annotate("segment", x = x_inner/3, xend = x_inner/3,
             y = z_lo, yend = z_hi,
             color = "black", linewidth = 0.8) +
    geom_text(
      data = plot_data %>% filter(!is.na(rv_label)),
      aes(x        = x_center,
          y        = y_center + ifelse(quadrant %in% inner_zones, 0, 2),
          label    = rv_label,
          size     = ifelse(quadrant %in% inner_zones, 3.5, 4.0),
          fontface = "bold")
    ) +
    scale_size_identity() +
    geom_text(
      data = plot_data %>%
        filter(!is.na(rv_label), !quadrant %in% inner_zones),
      aes(x = x_center, y = y_center - 2, label = quadrant, size = 3.5),
      color = "black"
    ) +
    scale_fill_gradient2(
      low = "#2166ac", mid = "#f7f7f7", high = "#d73027",
      midpoint = 0, limits = c(-rv_lim, rv_lim),
      oob = scales::squish, name = "RV"
    ) +
    scale_x_continuous(
      breaks = c(-x_outer, 0, x_outer),
      labels = c("1B", "", "3B")
    ) +
    scale_y_continuous(breaks = NULL) +
    coord_fixed(
      ratio  = 1,
      xlim   = c(-x_outer - 1, x_outer + 1),
      ylim   = c(z_outer_lo - 2, z_outer_hi + 2),
      expand = FALSE
    ) +
    labs(
      title    = paste0(catcher_name, " — Framing Map"),
      subtitle = paste0(catcher_team, " | ",
                        format(model_pitches, big.mark = ","),
                        " called pitches | ",
                        round(total_rv, 1), " RV"),
      x       = "Pitcher's Perspective",
      y       = NULL,
      caption = "Red = gains runs | Blue = loses runs | RV = framing runs saved"
    ) +
    theme_minimal() +
    theme(
      plot.title        = element_text(face = "bold", size = 15, hjust = 0.5),
      plot.subtitle     = element_text(size = 10, hjust = 0.5),
      plot.caption      = element_text(size = 8, hjust = 0.5),
      axis.title.x      = element_text(face = "bold", size = 10, hjust = 0.5),
      axis.text.x       = element_text(size = 9, face = "bold"),
      axis.text.y       = element_blank(),
      axis.ticks        = element_blank(),
      legend.title      = element_text(face = "bold", size = 8),
      legend.text       = element_text(size = 7),
      legend.key.size   = unit(0.35, "cm"),
      legend.position   = "right",
      legend.background = element_rect(fill = "white", color = "gray80"),
      panel.grid        = element_blank(),
      plot.margin       = margin(10, 10, 10, 10),
      plot.background   = element_rect(fill = "white", color = NA)
    )
}                        

# ============================================================
# Other before-app global loading
# ============================================================

# Put PitchGroupLB on the combined data first, so everything below inherits it
all_data <- all_data %>%
  mutate(PitchGroupLB = case_when(
    TaggedPitchType %in% c("Fastball","Cutter","Sinker","FastBall") ~ "Fastball",
    TaggedPitchType %in% c("Slider","Curveball","Sweeper")          ~ "Breaking",
    TaggedPitchType %in% c("Changeup","Splitter","Knuckleball")     ~ "Offspeed",
    TRUE ~ "Other"
  ))

# Re-derive the college subset on demand (used in the server; transient)
college_ref <- function() all_data %>% filter(Dataset == "College 2026")

# Startup precomputes: build a temp college slice, use it, throw it away
college_slice  <- all_data %>% filter(Dataset == "College 2026")
percentile_ref <- get_percentile_refs_hitter(college_slice)
sd_baselines   <- league_sd_baselines(college_slice, min_pa = 50)
lb_agg_full    <- batter_aggregation(college_slice)
START_COLS     <- grep("^starts_at_", names(all_data), value = TRUE)
rm(college_slice); gc()

# Player list + position dropdown choices
ALL_PLAYERS <- sort(unique(all_data$Batter))
POS_LABELS  <- toupper(sub("starts_at_", "", START_COLS))
POS_CHOICES <- setNames(START_COLS, POS_LABELS)

# Pitch abbreviations
PT_ABBR_MAP <- list(
  FF = c("Fastball","FastBall"),
  SI = "Sinker",
  SL = c("Slider","Sweeper"),
  CB = "Curveball",
  CH = c("Changeup", "ChangeUp", "Change up"),
  CT = "Cutter"
)

# App password
HF_PASSWORD <- Sys.getenv("APP_PASSWORD")

# ============ PRE COMPUTE FILTERS FOR SCOUTING TAB =====================
# Slider ranges
RELSPEED_RANGE <- range(all_data$RelSpeed,  na.rm = TRUE)
EV_RANGE       <- range(all_data$ExitSpeed, na.rm = TRUE)
STUFF_RANGE    <- range(all_data$stuff_plus, na.rm = TRUE)



#Friendly labels for aggregation columns
LB_LABELS <- c(
  Batter = "Name", BatterTeamName = "Team", BatterLeague = "Conf",
  primary_position = "Pos", BatterSide = "Hand",
  plate_appearances = "PA", at_bats = "AB", batted_balls = "BBE",
  batting_average = "AVG", expected_ba = "xBA", slugging = "SLG", expected_slugging = "xSLG",
  on_base_percentage = "OBP", woba = "wOBA", expected_woba = "xwOBA",
  hard_hit_rate = "HardHit%", exit_velo = "EV", exit_velo_50 = "EV50", exit_velo_90 = "EV90",
  max_exit_velo = "MaxEV", o_swing_rate = "O-Swing%", z_swing_rate = "Z-Swing%",
  swing_rate = "Swing%", whiff_rate = "Whiff%", o_contact_rate = "O-Contact%",
  z_contact_rate = "Z-Contact%", contact_rate = "Contact%", zone_rate = "Zone%",
  first_strike_rate = "F-Strike%", swinging_strike_rate = "SwStr%",
  called_strike_rate = "CStr%", csw_rate = "CSW%", ground_ball_rate = "GB%",
  line_drive_rate = "LD%", fly_ball_rate = "FB%", sweet_spot_rate = "SweetSpot%",
  pull_rate = "Pull%", center_rate = "Center%", oppo_rate = "Oppo%",
  strikeout_rate = "K%", walk_rate = "BB%", home_run_rate = "HR%",
  pull_air_rate = "PullAir%", hr_per_fly_ball = "HR/FB%"
)

#Identity columns always shown (not user-toggled)
LB_ID_COLS <- c("Batter","BatterTeamName","BatterLeague","primary_position","BatterSide")

#Percent-formatted (0-1) columns
LB_PCT_COLS <- c("hard_hit_rate","o_swing_rate","z_swing_rate","swing_rate","whiff_rate",
                 "o_contact_rate","z_contact_rate","contact_rate","zone_rate","first_strike_rate",
                 "swinging_strike_rate","called_strike_rate","csw_rate","ground_ball_rate",
                 "line_drive_rate","fly_ball_rate","sweet_spot_rate","pull_rate","center_rate",
                 "oppo_rate","strikeout_rate","walk_rate","home_run_rate","pull_air_rate","hr_per_fly_ball")

#3-decimal columns
LB_DEC3_COLS <- c("batting_average","expected_ba","slugging","expected_slugging",
                  "on_base_percentage","woba","expected_woba")

#EV (1-decimal) columns
LB_EV_COLS <- c("exit_velo","exit_velo_50","exit_velo_90","max_exit_velo")

#Toggleable + thresholdable numeric metric columns
LB_METRIC_COLS <- setdiff(names(LB_LABELS), LB_ID_COLS)

#Default numeric columns shown initially
LB_DEFAULT_COLS <- c("plate_appearances","expected_woba","exit_velo_90","hard_hit_rate","whiff_rate","walk_rate")

# ============================================================
# UI Helper Functions
# ============================================================
stat_box <- function(val, lbl, delta = NULL, up = TRUE, fill_pct = NULL, orange = FALSE) {
  bar_color <- if (orange) HAWKS_ORANGE else HAWKS_BLUE
  tags$div(class = "stat-box",
           tags$div(class = "stat-val", val),
           tags$div(class = "stat-lbl", lbl),
           if (!is.null(delta))
             tags$div(class = paste("stat-delta", if (up) "up" else "dn"),
                      if (up) "\u25b2" else "\u25bc", delta),
           if (!is.null(fill_pct))
             tags$div(class = "stat-bar",
                      tags$div(class = "stat-bar-fill",
                               style = glue("width:{fill_pct}%; background:{bar_color};")))
  )
}

fp_group <- function(lbl, ...) {
  tags$div(class = "fp-group",
           tags$span(class = "fp-label", lbl), ...)
}

fp_pills <- function(id, choices, selected = choices[1]) {
  tags$div(class = "fp-pills", id = paste0(id, "_pills"),
           lapply(choices, function(ch) {
             tags$span(
               class      = paste("fp-pill", if (ch %in% selected) "active" else ""),
               `data-group` = id, `data-val` = ch,
               onclick    = "pillToggle(this)", ch
             )
           })
  )
}

# ============================================================
# Filter Panels for each Tab
# ============================================================
filter_panel_ui <- function(tab_id) {
  core <- tagList(
    tags$div(class = "fp-section", "Global"),
    fp_group("Date range",
             tags$div(style = "display:flex; gap:5px;",
                      dateInput("date_from", NULL, value = "2025-06-01", width = "100%"),
                      dateInput("date_to",   NULL, value = "2026-08-15", width = "100%")
             )
    ),
    fp_group("Pitcher hand",
             fp_pills("pitcher_hand", c("All","RHP","LHP"), selected = "All")
    ),
    fp_group("Count",
             fp_pills("count_state", c("All","Ahead","Even","Behind","2-strike"), selected = "All")
    )
  )
  
  tab_filters <- switch(tab_id,
                        "overview" = tagList(),   # globals only
                        
                        "swing_decisions" = tagList(
                          tags$div(class = "fp-section", style = "margin-top:14px;", "Swing filters"),
                          fp_group("Pitch result",
                                   fp_pills("pitch_result",
                                            c("All","In play out","In play hit","Whiff","Foul","Take"),
                                            selected = "All")
                          ),
                          fp_group("Exit velo (mph)",
                                   sliderInput("sd_ev", NULL,
                                               min = floor(EV_RANGE[1]), max = ceiling(EV_RANGE[2]),
                                               value = c(floor(EV_RANGE[1]), ceiling(EV_RANGE[2])),
                                               step = 1, width = "100%")
                          ),
                          fp_group("Pitch velo (mph)",
                                   sliderInput("sd_pitchvelo", NULL,
                                               min = floor(RELSPEED_RANGE[1]), max = ceiling(RELSPEED_RANGE[2]),
                                               value = c(floor(RELSPEED_RANGE[1]), ceiling(RELSPEED_RANGE[2])),
                                               step = 1, width = "100%")
                          ),
                          fp_group("Pitch type",
                                   fp_pills("pitch_type", c("All","FF","SI","SL","CB","CH","CT"), selected = "All")
                          )
                        ),
                        
                        "contact" = tagList(
                          tags$div(class = "fp-section", style = "margin-top:14px;", "Contact filters"),
                          fp_group("Pitch result",
                                   fp_pills("pitch_result",
                                            c("All","In play out","In play hit","Whiff","Foul","Take"),
                                            selected = "All")
                          ),
                          fp_group("Contact type",
                                   fp_pills("contact_type", c("All","GB","LD","FB","PO"), selected = "All")
                          ),
                          fp_group("Pitch type",
                                   fp_pills("pitch_type", c("All","FF","SI","SL","CB","CH","CT"), selected = "All")
                          )
                        ),
                        
                        "scouting" = tagList(
                          tags$div(class = "fp-section", style = "margin-top:14px;", "Pitch subset"),
                          fp_group("Pitch group",
                                   fp_pills("lb_pitch_group", c("All","Fastball","Breaking","Offspeed"), selected = "All")
                          ),
                          fp_group("Pitch speed (mph)",
                                   sliderInput("lb_relspeed", NULL,
                                               min = floor(RELSPEED_RANGE[1]), max = ceiling(RELSPEED_RANGE[2]),
                                               value = c(floor(RELSPEED_RANGE[1]), ceiling(RELSPEED_RANGE[2])),
                                               step = 1, width = "100%")
                          ),
                          fp_group("Stuff+",
                                   sliderInput("lb_stuff", NULL,
                                               min = floor(STUFF_RANGE[1]), max = ceiling(STUFF_RANGE[2]),
                                               value = c(floor(STUFF_RANGE[1]), ceiling(STUFF_RANGE[2])),
                                               step = 1, width = "100%")
                          ),
                          tags$div(class = "fp-section", style = "margin-top:14px;", "Player filters"),
                          fp_group("Min PA",
                                   numericInput("lb_min_pa", NULL, value = 25, min = 0, max = 500, width = "100%")
                          ),
                          fp_group("Position",
                                   selectInput("lb_position", NULL, choices = c("Any" = "Any", POS_CHOICES), width = "100%")
                          ),
                          fp_group("Min starts at position",
                                   numericInput("lb_min_gp", NULL, value = 0, min = 0, max = 100, width = "100%")
                          ),
                          fp_group("Batter hand",
                                   fp_pills("lb_hand", c("All","RHH","LHH"), selected = "All")
                          ),
                          fp_group("Date range",
                                   tags$div(style = "display:flex; gap:5px;",
                                            dateInput("lb_date_from", NULL, value = NA, width = "100%"),
                                            dateInput("lb_date_to",   NULL, value = NA, width = "100%")
                                   )
                          )
                        ),
                        "model" = tagList(
                          tags$div(class = "fp-section", style = "margin-top:14px;", "Model options"),
                          fp_group("Target",
                                   selectInput("model_target", NULL,
                                               choices = c("WAR","wRC+","xwOBA","Hard hit %"), width = "100%")
                          ),
                          fp_group("Conference context",
                                   selectInput("conf_context", NULL,
                                               choices = c("Cape Cod League","ACC","SEC","Big 12","Pac-12"),
                                               width = "100%")
                          )
                        ),
                        "strength" = tagList(
                          tags$div(class = "fp-section", style = "margin-top:14px;", "Note"),
                          tags$div(style = "font-size:11px; color:#6b7280; line-height:1.5;",
                                   "Season-long strength-of-pitching metrics. Global filters above do not affect this tab.")
                        ),
                        tagList()
  )
  
  tags$div(
    style = "height:100%; display:flex; flex-direction:column;",
    tags$div(style = "flex:1; overflow-y:auto; padding:14px 13px;", core, tab_filters),
    tags$div(
      style = glue("padding:10px 13px; border-top:1px solid {HAWKS_BORDER};"),
      tags$button("Apply", class = "fp-apply",
                  onclick = "Shiny.setInputValue('apply_filters', Math.random())"),
      tags$div(class = "fp-reset",
               onclick = "Shiny.setInputValue('reset_filters', Math.random())",
               "Reset all")
    )
  )
}

# ============================================================
# Tab content
# ============================================================
tab_overview <- function() tagList(
  tags$div(class = "data-card", style = "margin-bottom:16px;",
           tags$div(class = "data-card-hdr",
                    tags$span(class = "data-card-title", "Batter summary"),
                    tags$span(class = "data-card-sub", "By pitch group, handedness, opponent level")
           ),
           tags$div(class = "data-card-body", gt_output("gt_batter_summary"))
  ),
  tags$div(style = "display:grid; grid-template-columns:1fr 1fr; gap:14px;",
           tags$div(class = "data-card",
                    tags$div(class = "data-card-hdr",
                             tags$span(class = "data-card-title", "Percentile profile"),
                             tags$span(class = "data-card-sub", "vs. college 2026 dataset")
                    ),
                    tags$div(class = "data-card-body", plotOutput("plot_percentiles", height = "420px"))
           ),
           tags$div(class = "data-card",
                    tags$div(class = "data-card-hdr",
                             tags$span(class = "data-card-title", "Spray chart"),
                             tags$span(class = "data-card-sub", "Hits only")
                    ),
                    tags$div(class = "data-card-body", plotlyOutput("plot_spray_overview", height = "420px"))
           )
  )
)

tab_swing_decisions <- function() tagList(
  tags$div(style = "display:grid; grid-template-columns:0.8fr 1.4fr; gap:14px; align-items:stretch;",
           tags$div(class = "data-card",
                    tags$div(class = "data-card-hdr",
                             tags$span(class = "data-card-title", "Zone breakdown"),
                             tags$span(class = "data-card-sub", "Swing / take / whiff by location")),
                    tags$div(class = "data-card-body", plotOutput("plot_zone_boxes", height = "640px"))
           ),
           tags$div(style = "display:flex; flex-direction:column; gap:14px;",
                    tags$div(class = "data-card",
                             tags$div(class = "data-card-hdr",
                                      tags$span(class = "data-card-title", "Plate discipline"),
                                      tags$span(class = "data-card-sub", "vs. league (±2 SD color scale)")),
                             tags$div(class = "data-card-body", gt_output("gt_discipline"))
                    ),
                    tags$div(class = "data-card",
                             tags$div(class = "data-card-hdr",
                                      tags$span(class = "data-card-title", "Strike zone breakdown"),
                                      tags$span(class = "data-card-sub", "By zone region")),
                             tags$div(class = "data-card-body", gt_output("gt_zones"))
                    )
           )
  )
)

tab_contact <- function() tagList(
  tags$div(style = "display:grid; grid-template-columns:1fr 1fr; gap:14px; margin-bottom:14px; align-items:start;",
           tags$div(class = "data-card",
                    tags$div(class = "data-card-hdr",
                             tags$span(class = "data-card-title", "Expected vs actual"),
                             tags$span(class = "data-card-sub", "BA / SLG / wOBA")),
                    tags$div(class = "data-card-body", gt_output("gt_xstats"))
           ),
           tags$div(class = "data-card",
                    tags$div(class = "data-card-hdr",
                             tags$span(class = "data-card-title", "Batted-ball profile"),
                             tags$span(class = "data-card-sub", "Direction & contact type vs league")),
                    tags$div(class = "data-card-body", gt_output("gt_batted_ball"))
           )
  ),
  tags$div(style = "display:grid; grid-template-columns:1fr 1fr; gap:14px; margin-bottom:14px;",
           tags$div(class = "data-card",
                    tags$div(class = "data-card-hdr",
                             tags$span(class = "data-card-title", "EV by launch angle"),
                             tags$span(class = "data-card-sub", "Polar contact profile")),
                    tags$div(class = "data-card-body", plotOutput("plot_ev_la_polar", height = "420px"))
           ),
           tags$div(class = "data-card",
                    tags$div(class = "data-card-hdr",
                             tags$span(class = "data-card-title", "Exit velocity distribution"),
                             tags$span(class = "data-card-sub", "vs league")),
                    tags$div(class = "data-card-body", plotOutput("plot_ev_density", height = "420px"))
           )
  ),
  tags$div(style = "display:grid; grid-template-columns:1fr 1fr; gap:14px;",
           tags$div(class = "data-card",
                    tags$div(class = "data-card-hdr",
                             tags$span(class = "data-card-title", "xwOBA heatmap"),
                             tags$span(class = "data-card-sub", "By pitch location")),
                    tags$div(class = "data-card-body", plotOutput("plot_xwoba_heatmap", height = "440px"))
           ),
           tags$div(class = "data-card",
                    tags$div(class = "data-card-hdr",
                             tags$span(class = "data-card-title", "Exit velocity heatmap"),
                             tags$span(class = "data-card-sub", "By pitch location")),
                    tags$div(class = "data-card-body", plotOutput("plot_ev_heatmap", height = "440px"))
           )
  )
)

tab_scouting <- function() tagList(
  tags$div(class = "data-card",
           tags$div(class = "data-card-hdr",
                    tags$span(class = "data-card-title", "Custom leaderboard"),
                    tags$span(class = "data-card-sub", "Choose columns, then set metric thresholds")),
           tags$div(class = "data-card-body",
                    tags$div(style = glue("margin-bottom:14px; padding-bottom:12px; border-bottom:1px solid {HAWKS_BORDER};"),
                             tags$div(class = "fp-label", style = "margin-bottom:6px; font-weight:700;", "Step 1 · Columns to display"),
                             uiOutput("lb_column_picker")
                    ),
                    tags$div(style = glue("margin-bottom:14px; padding-bottom:12px; border-bottom:1px solid {HAWKS_BORDER};"),
                             tags$div(class = "fp-label", style = "margin-bottom:6px; font-weight:700;", "Step 2 · Metric thresholds"),
                             uiOutput("lb_threshold_builder")
                    ),
                    DTOutput("lb_table")
           )
  )
)

tab_model <- function() tagList(
  tags$div(class = "data-card",
           tags$div(class = "data-card-hdr",
                    tags$span(class = "data-card-title", "Model"),
                    tags$span(class = "data-card-sub", "Bayesian WAR prediction")),
           tags$div(class = "data-card-body",
                    tags$div(style = glue("padding:60px 20px; text-align:center; color:{HAWKS_GRAY}; font-size:16px; font-weight:600;"),
                             "Coming soon"))
  )
)

tab_catcher_framing <- function() {
  tagList(
    
    # ── Row 1: Leaderboard ──────────────────────────────────────────────────
    tags$div(class = "data-card", style = "margin-bottom: 16px;",
             tags$div(class = "data-card-hdr",
                      tags$span(class = "data-card-title", "Catcher Framing Leaderboard"),
                      tags$span(class = "data-card-sub",
                                "2025-2026 NCAA Baseball | GAMM Model | 500+ called pitches")
             ),
             tags$div(class = "data-card-body",
                      
                      # Leaderboard filters
                      tags$div(
                        style = glue("display:flex; gap:16px; align-items:flex-end;
                        flex-wrap:wrap; margin-bottom:14px;
                        padding-bottom:12px;
                        border-bottom:1px solid {HAWKS_BORDER};"),
                        
                        tags$div(
                          tags$div(class = "fp-label", "Conference"),
                          selectInput("cf_conf", NULL,
                                      choices  = c("All", sort(unique(framing_combined$umpire_conference))),
                                      selected = "All",
                                      width    = "160px")
                        ),
                        
                        tags$div(
                          tags$div(class = "fp-label", "Season"),
                          tags$div(
                            style = "display:flex; gap:6px;",
                            tags$span(class = "fp-pill",        id = "cf_season_combined", onclick = "cfSeasonToggle('combined')", "Combined"),
                            tags$span(class = "fp-pill",        id = "cf_season_2025",     onclick = "cfSeasonToggle('2025')",    "2025"),
                            tags$span(class = "fp-pill active", id = "cf_season_2026",     onclick = "cfSeasonToggle('2026')",    "2026")
                          )
                        ),
                        
                        tags$div(
                          tags$div(class = "fp-label", "Season"),
                          tags$div(
                            style = "display:flex; gap:6px;",
                            tags$span(class = "fp-pill",        id = "cf_season_combined", onclick = "cfSeasonToggle('combined')", "Combined"),
                            tags$span(class = "fp-pill",        id = "cf_season_2025",     onclick = "cfSeasonToggle('2025')",    "2025"),
                            tags$span(class = "fp-pill active", id = "cf_season_2026",     onclick = "cfSeasonToggle('2026')",    "2026")
                          )
                        ),
                        
                        tags$div(
                          tags$div(class = "fp-label", "Sort By"),
                          tags$div(
                            style = "display:flex; gap:6px;",
                            tags$span(
                              class = "fp-pill active",
                              id    = "cf_sort_runs",
                              onclick = "cfSortToggle('runs_saved')",
                              "Runs Saved"
                            ),
                            tags$span(
                              class = "fp-pill",
                              id    = "cf_sort_strikes",
                              onclick = "cfSortToggle('framing_strikes')",
                              "Framing Strikes"
                            ),
                            tags$span(
                              class = "fp-pill",
                              id    = "cf_sort_rate",
                              onclick = "cfSortToggle('framing_strikes_per_1000')",
                              "Rate/1K"
                            )
                          )
                        ),
                        
                        tags$div(
                          tags$div(class = "fp-label", "Throwing Metrics"),
                          checkboxInput("cf_show_throws", "Show pop time & velo", value = FALSE)
                        )
                      ),
                      
                      DTOutput("cf_leaderboard_table")
             )
    ),
    
    # ── Row 2: Zone Map ─────────────────────────────────────────────────────
    tags$div(
      style = "display:grid; grid-template-columns:220px 1fr; gap:16px; align-items:start;",
      
      # Left: catcher selector + stats
      tags$div(class = "data-card",
               tags$div(class = "data-card-hdr",
                        tags$span(class = "data-card-title", "Zone Map"),
                        tags$span(class = "data-card-sub", "Select a catcher")
               ),
               tags$div(class = "data-card-body",
                        
                        tags$div(class = "fp-label", "Season"),
                        tags$div(
                          style = "display:flex; gap:6px; margin-bottom:10px;",
                          tags$span(
                            class = "fp-pill",
                            id    = "cf_zone_season_combined",
                            onclick = "cfZoneSeasonToggle('combined')",
                            "Combined"
                          ),
                          tags$span(
                            class = "fp-pill",
                            id    = "cf_zone_season_2025",
                            onclick = "cfZoneSeasonToggle('2025')",
                            "2025"
                          ),
                          tags$span(
                            class = "fp-pill active",
                            id    = "cf_zone_season_2026",
                            onclick = "cfZoneSeasonToggle('2026')",
                            "2026"
                          )
                        ),
                        
                        tags$div(class = "fp-label", "Filter by Conference"),
                        selectInput("cf_zone_conf", NULL,
                                    choices  = c("All", sort(unique(framing_combined$umpire_conference))),
                                    selected = "All",
                                    width    = "100%"),
                        
                        tags$div(class = "fp-label", style = "margin-top:10px;", "Catcher"),
                        selectInput("cf_catcher", NULL,
                                    choices  = NULL,
                                    width    = "100%"),
                        
                        uiOutput("cf_stats_box")
               )
      ),
      
      # Right: zone plot
      tags$div(class = "data-card",
               tags$div(class = "data-card-hdr",
                        tags$span(class = "data-card-title", "Framing Zone Map"),
                        tags$span(class = "data-card-sub",
                                  "RV by zone | Red = gains | Blue = loses")
               ),
               tags$div(class = "data-card-body",
                        plotOutput("cf_zone_plot", height = "520px", width = "460px")
               )
      )
    )
  )
}         

tab_strength <- function() tagList(
  tags$div(style = "display:grid; grid-template-columns:1fr 1fr; gap:14px; margin-bottom:14px; align-items:start;",
           tags$div(class = "data-card",
                    tags$div(class = "data-card-hdr",
                             tags$span(class = "data-card-title", "Run value vs expected"),
                             tags$span(class = "data-card-sub", "Raw & 100-scaled (mean 100, SD 10)")),
                    tags$div(class = "data-card-body", gt_output("sop_rv_table"))
           ),
           tags$div(class = "data-card",
                    tags$div(class = "data-card-hdr",
                             tags$span(class = "data-card-title", "xwOBA vs expected"),
                             tags$span(class = "data-card-sub", "Raw & 100-scaled (mean 100, SD 10)")),
                    tags$div(class = "data-card-body", gt_output("sop_xw_table"))
           )
  ),
  tags$div(style = "display:grid; grid-template-columns:1fr 1fr; gap:14px; margin-bottom:14px;",
           tags$div(class = "data-card",
                    tags$div(class = "data-card-hdr",
                             tags$span(class = "data-card-title", "Pitch-level shift"),
                             tags$span(class = "data-card-sub", "Pitching+ distribution vs NCAA D1")),
                    tags$div(class = "data-card-body", plotOutput("sop_shift_pitch", height = "420px"))
           ),
           tags$div(class = "data-card",
                    tags$div(class = "data-card-hdr",
                             tags$span(class = "data-card-title", "Pitcher-level shift"),
                             tags$span(class = "data-card-sub", "Pitcher Pitching+ distribution vs NCAA D1")),
                    tags$div(class = "data-card-body", plotOutput("sop_shift_pitcher", height = "420px"))
           )
  ),
  tags$div(style = "display:grid; grid-template-columns:1fr 1fr; gap:14px;",
           tags$div(class = "data-card",
                    tags$div(class = "data-card-hdr",
                             tags$span(class = "data-card-title", "RV by Pitching+"),
                             tags$span(class = "data-card-sub", "Per-pitch run value faced")),
                    tags$div(class = "data-card-body", plotOutput("sop_per_pitch", height = "420px"))
           ),
           tags$div(class = "data-card",
                    tags$div(class = "data-card-hdr",
                             tags$span(class = "data-card-title", "xwOBA by pitcher Pitching+"),
                             tags$span(class = "data-card-sub", "Aggregate pitcher quality faced")),
                    tags$div(class = "data-card-body", plotOutput("sop_per_pitcher", height = "420px"))
           )
  )
)

# ============================================================
# Defining Tabs
# ============================================================
TABS <- list(
  list(id = "overview",        label = "Overview",           icon = "ti-layout-dashboard"),
  list(id = "swing_decisions", label = "Swing decisions",    icon = "ti-eye"),
  list(id = "contact",         label = "Quality of contact", icon = "ti-chart-bar"),
  list(id = "scouting",        label = "Scouting",           icon = "ti-binoculars"),
  list(id = "model",           label = "Model",              icon = "ti-cpu"),
  list(id = "catcher_framing", label = "Catcher Framing", icon = "ti-shield"),
  list(id = "strength",        label = "Strength of Pitching", icon = "ti-trending-up")
)


# ============================================================
# UI
# ============================================================

#Login
login_css <- tags$style(HTML("
  #login_screen { position:fixed; top:0; left:0; right:0; bottom:0; z-index:9999;
    display:flex; flex-direction:column; align-items:center; justify-content:center;
    background:linear-gradient(135deg,#001a3a 0%,#003366 40%,#0a4a8a 100%);
    transition:opacity .8s ease, transform .8s ease; }
  #login_screen.fade-out { opacity:0; transform:scale(1.02); pointer-events:none; }
  #login_screen .login-logo { width:120px; height:120px; margin-bottom:20px; border-radius:50%;
    object-fit:cover; border:3px solid rgba(255,165,0,.6); box-shadow:0 0 30px rgba(255,165,0,.2); }
  #login_screen .login-title { font-size:42px; font-weight:800; color:#fff; letter-spacing:1.5px;
    margin-bottom:6px; text-align:center; }
  #login_screen .login-subtitle { font-size:16px; color:rgba(255,165,0,.7); letter-spacing:3px;
    text-transform:uppercase; margin-bottom:40px; }
  #login_screen .login-accent { width:60px; height:3px; background:#FF8C00; margin:0 auto 30px;
    border-radius:2px; }
  #login_screen .login-box { background:rgba(255,255,255,.06); border:1px solid rgba(255,165,0,.2);
    border-radius:12px; padding:32px 40px; backdrop-filter:blur(10px); width:340px; text-align:center; }
  #login_screen .login-box input[type='password'] { width:100%; padding:12px 16px;
    border:1px solid rgba(255,165,0,.3); border-radius:6px; background:rgba(255,255,255,.08);
    color:#fff; font-size:15px; margin-bottom:16px; outline:none; transition:border-color .3s;
    text-align:center; letter-spacing:2px; }
  #login_screen .login-box input[type='password']:focus { border-color:#FF8C00; }
  #login_screen .login-box input[type='password']::placeholder { color:rgba(255,255,255,.35); letter-spacing:1px; }
  #login_screen .login-btn { width:100%; padding:12px; border:none; border-radius:6px;
    background:#FF8C00; color:#fff; font-size:14px; font-weight:700; letter-spacing:1px;
    text-transform:uppercase; cursor:pointer; transition:background .3s, transform .15s; }
  #login_screen .login-btn:hover { background:#e67e00; transform:translateY(-1px); }
  #login_screen .login-error { color:#ff6b6b; font-size:13px; margin-top:12px; min-height:20px; }
"))


login_overlay <- tags$div(id = "login_screen",
                          tags$img(class = "login-logo", src = logo_uri),
                          tags$div(class = "login-title", "Hitters App"),
                          tags$div(class = "login-accent"),
                          tags$div(class = "login-subtitle", "Hyannis Harbor Hawks"),
                          tags$div(class = "login-box",
                                   tags$input(id = "login_pw", type = "password", placeholder = "Enter password"),
                                   tags$button(id = "login_btn", class = "login-btn", "Enter"),
                                   tags$div(id = "login_error", class = "login-error")
                          )
)

login_js <- tags$script(HTML(paste0("
  var APP_PASSWORD = '", HF_PASSWORD, "';
  function tryLogin() {
    var pw = document.getElementById('login_pw').value;
    if (pw === APP_PASSWORD) {
      document.getElementById('login_screen').classList.add('fade-out');
      setTimeout(function(){ document.getElementById('login_screen').style.display = 'none'; }, 800);
    } else {
      document.getElementById('login_error').textContent = 'Incorrect password';
      document.getElementById('login_pw').value = '';
      document.getElementById('login_pw').style.borderColor = '#ff6b6b';
      setTimeout(function(){
        document.getElementById('login_error').textContent = '';
        document.getElementById('login_pw').style.borderColor = 'rgba(255,165,0,0.3)';
      }, 2000);
    }
  }
  document.addEventListener('DOMContentLoaded', function(){
    document.getElementById('login_btn').addEventListener('click', tryLogin);
    document.getElementById('login_pw').addEventListener('keydown', function(e){
      if (e.key === 'Enter') tryLogin();
    });
  });
")))

#App           
ui <- fluidPage(
  theme = hawks_theme,
  hawks_css,
  tags$link(rel = "stylesheet",
            href = "https://cdn.jsdelivr.net/npm/@tabler/icons-webfont@latest/dist/tabler-icons.min.css"),
  login_css,
  
  tags$style(HTML(glue("
    body {{ margin:0; overflow:hidden; background:{HAWKS_LIGHT}; }}

    /* ── Top bar ── */
    .hawks-topbar {{
      background:{HAWKS_DARK};
      padding:0 24px;
      height:auto;
      display:flex;
      align-items:center;
      justify-content:space-between;
      flex-shrink:0;
      flex-wrap:wrap;
      gap:0;
      border-bottom:3px solid {HAWKS_ORANGE};
    }}

    .topbar-left {{
      display:flex; align-items:center; gap:20px; padding:14px 0;
    }}
    .topbar-title {{
      color:#fff; font-size:40px; font-weight:800; letter-spacing:-.3px;
      text-align:center; flex:1; white-space:nowrap;
    }}

    /* left brand block */
    .topbar-brand {{
      display:flex; align-items:center; gap:10px; padding:14px 0;
    }}
    .topbar-brand .app-title {{
      color:#fff; font-size:16px; font-weight:800; letter-spacing:-.2px;
    }}

    /* dataset checkboxes in the middle of topbar */
    .topbar-datasets {{
      display:flex; align-items:center; gap:6px; padding:14px 0;
    }}
    .ds-label {{
      font-size:10px; font-weight:700; text-transform:uppercase;
      letter-spacing:.08em; color:#ffffff55; margin-right:4px;
    }}
    .ds-check {{
      display:flex; align-items:center; gap:5px;
      background:#ffffff12; border:1px solid #ffffff22;
      border-radius:5px; padding:4px 10px; cursor:pointer;
      transition:background .15s, border-color .15s;
    }}
    .ds-check:hover {{ background:#ffffff1e; }}
    .ds-check.on {{
      background:{HAWKS_BLUE}55; border-color:{HAWKS_BLUE};
    }}
    .ds-check input {{ accent-color:{HAWKS_ORANGE}; cursor:pointer; margin:0; }}
    .ds-check span {{
      font-size:11px; font-weight:600; color:#ffffffcc;
      white-space:nowrap;
    }}
    .ds-check.on span {{ color:#fff; }}

    /* right: player selector */
    .topbar-player {{
      display:flex; flex-direction:column;
      align-items:flex-start; gap:3px; padding:10px 0;
    }}
    .topbar-player .player-label {{
      font-size:9px; font-weight:700; text-transform:uppercase;
      letter-spacing:.1em; color:#ffffff55;
    }}
    .topbar-player .selectize-input {{
      background:#ffffff14 !important;
      border:1px solid #ffffff30 !important;
      border-radius:6px !important;
      color:#fff !important;
      font-size:13px !important;
      font-weight:600 !important;
      min-width:200px;
      padding:6px 10px !important;
    }}
    .topbar-player .selectize-input.focus {{
      border-color:{HAWKS_ORANGE} !important;
      box-shadow:none !important;
    }}
    .topbar-player .selectize-dropdown {{
      border:1px solid {HAWKS_BORDER};
      border-radius:6px;
      font-size:12px;
    }}

    /* ── Tab strip ── */
    .hawks-tabs {{
      background:#fff;
      border-bottom:1px solid {HAWKS_BORDER};
      padding:0 20px;
      display:flex;
      flex-shrink:0;
      overflow-x:auto;
    }}
    .h-tab {{
      padding:11px 15px;
      font-size:12px; font-weight:500; color:{HAWKS_GRAY};
      border-bottom:2px solid transparent;
      cursor:pointer; white-space:nowrap;
      display:flex; align-items:center; gap:6px;
      transition:color .15s, border-color .15s;
    }}
    .h-tab:hover  {{ color:#374151; }}
    .h-tab.active {{ color:{HAWKS_BLUE}; border-bottom-color:{HAWKS_BLUE}; font-weight:600; }}

    /* ── Body ── */
    .hawks-body  {{ display:flex; flex:1; overflow:hidden; }}
    .filter-panel {{
      width:210px; min-width:210px;
      background:#fff;
      border-right:1px solid {HAWKS_BORDER};
      display:flex; flex-direction:column;
      flex-shrink:0; overflow:hidden;
    }}
    .hawks-content {{ flex:1; overflow-y:auto; padding:20px; }}

    /* shell */
    .hawks-shell {{
      display:flex; flex-direction:column; height:100vh; overflow:hidden;
    }}
    .hawks-main  {{ display:flex; flex-direction:column; flex:1; overflow:hidden; }}

    /* stat grid */
    .stat-grid {{
      display:grid; grid-template-columns:repeat(4,1fr);
      gap:12px; margin-bottom:16px;
    }}

    /* pill toggle JS hook */
    .fp-pill.active {{
      background:#164EA714; border-color:#164EA755;
      color:{HAWKS_BLUE}; font-weight:600;
    }}
  "))),
  
  tags$script(HTML(glue("
    function setTab(tabId) {{
      document.querySelectorAll('.h-tab').forEach(function(el) {{
        el.classList.toggle('active', el.dataset.tab === tabId);
      }});
      Shiny.setInputValue('active_tab', tabId, {{priority:'event'}});
    }}

    function pillToggle(el) {{
      var group = el.dataset.group;
      var val   = el.dataset.val;
      if (val === 'All') {{
        document.querySelectorAll('[data-group=\"'+group+'\"]').forEach(function(p) {{
          p.classList.remove('active');
        }});
        el.classList.add('active');
      }} else {{
        var allPill = document.querySelector('[data-group=\"'+group+'\"][data-val=\"All\"]');
        if (allPill) allPill.classList.remove('active');
        el.classList.toggle('active');
      }}
      var selected = [];
      document.querySelectorAll('[data-group=\"'+group+'\"].active').forEach(function(p) {{
        selected.push(p.dataset.val);
      }});
      Shiny.setInputValue('pill_'+group, selected, {{priority:'event'}});
    }}

    var cf_season = '2026';
    var cf_sort   = 'runs_saved';

    function cfSeasonToggle(val) {{
      cf_season = val;
      ['combined','2025','2026'].forEach(function(v) {{
        var el = document.getElementById('cf_season_' + v);
        if (el) el.classList.toggle('active', v === val);
      }});
      Shiny.setInputValue('cf_season', val, {{priority:'event'}});
    }}

    function cfSortToggle(val) {{
      cf_sort = val;
      var suffixMap = {{
        'runs_saved': 'runs',
        'framing_strikes': 'strikes',
        'framing_strikes_per_1000': 'rate'
      }};
      Object.keys(suffixMap).forEach(function(v) {{
        var el = document.getElementById('cf_sort_' + suffixMap[v]);
        if (el) el.classList.toggle('active', v === val);
      }});
      Shiny.setInputValue('cf_sort', val, {{priority:'event'}});
    }}

    var cf_zone_season = '2026';

    function cfZoneSeasonToggle(val) {{
      cf_zone_season = val;
      ['combined','2025','2026'].forEach(function(v) {{
        var el = document.getElementById('cf_zone_season_' + v);
        if (el) el.classList.toggle('active', v === val);
      }});
      Shiny.setInputValue('cf_zone_season', val, {{priority:'event'}});
    }}

    function toggleDataset(el, val) {{
      el.classList.toggle('on');
      var selected = [];
      document.querySelectorAll('.ds-check.on').forEach(function(d) {{
        selected.push(d.dataset.val);
      }});
      Shiny.setInputValue('selected_datasets', selected, {{priority:'event'}});
    }}
  "))),
  
  tags$div(
    class = "hawks-shell",
    
    # ============================================================
    # UI Helper Functions
    # ============================================================
    tags$div(
      class = "hawks-topbar",
      
      # LEFT: brand + dataset
      tags$div(class = "topbar-left",
               tags$div(
                 class = "topbar-brand",
                 tags$svg(width="24",height="24",viewBox="0 0 30 30",fill="none",
                          tags$polygon(points="15,2 28,26 15,21 2,26",fill=HAWKS_ORANGE,opacity="0.9"),
                          tags$polygon(points="15,2 15,21 2,26",fill="#fff",opacity="0.18")
                 ),
                 tags$span(class="app-title","Hitters")
               ),
               tags$div(
                 class = "topbar-datasets",
                 tags$span(class = "ds-label", "Dataset"),
                 tags$div(
                   class = "ds-check on", `data-val` = "College 2026",
                   onclick = "toggleDataset(this)",
                   tags$input(type = "checkbox", checked = NA, onclick = "event.stopPropagation()"),
                   tags$span("College 2026")
                 ),
                 tags$div(class = "ds-check on", `data-val` = "Cape 2026",
                          onclick = "toggleDataset(this)",
                          tags$input(type = "checkbox", checked = NA, onclick = "event.stopPropagation()"),
                          tags$span("Cape 2026")
                 )
               )
      ),
      
      # CENTER: big title
      tags$div(class = "topbar-title", "Hyannis Harbor Hawks Analytics"),
      
      # RIGHT: player selector
      tags$div(
        class = "topbar-player",
        tags$div(class="player-label","Player"),
        selectInput("selected_player", NULL,
                    choices  = ALL_PLAYERS,
                    selected = ALL_PLAYERS[1],
                    width    = "210px")
      )
    ),
    
    tags$div(
      class = "hawks-main",
      
      # Tab strip
      tags$div(
        class = "hawks-tabs",
        tagList(lapply(TABS, function(t) {
          tags$div(
            class      = paste("h-tab", if (t$id == "overview") "active" else ""),
            `data-tab` = t$id,
            onclick    = glue("setTab('{t$id}')"),
            tags$i(class=glue("ti {t$icon}"), style="font-size:13px;"),
            t$label
          )
        }))
      ),
      
      # Body: filter + content
      tags$div(
        class = "hawks-body",
        tags$div(class="filter-panel", uiOutput("ui_filter_panel")),
        tags$div(class="hawks-content", uiOutput("ui_tab_content"))
      )
    )
  ),
  login_overlay,
  login_js
)

# ============================================================
# Server function
# ============================================================
server <- function(input, output, session) {
  
  active_data <- reactive({
    sel <- input$selected_datasets
    if (is.null(sel) || length(sel) == 0) sel <- c("College 2026", "Cape 2026")
    all_data %>% filter(Dataset %in% sel)
  })
  
  observeEvent(input$selected_datasets, {
    players <- sort(unique(active_data()$Batter))
    updateSelectInput(session, "selected_player", choices = players,
                      selected = if (input$selected_player %in% players) input$selected_player else players[1])
  }, ignoreNULL = FALSE)
  
  player_data <- reactive({
    req(input$selected_player)
    active_data() %>%
      filter(Batter == input$selected_player)
  })
  
  # ---- Applied-filter state (updates only on Apply) ----
  applied_filters <- reactiveVal(list())
  
  observeEvent(input$apply_filters, {
    applied_filters(list(
      tab          = input$active_tab %||% "overview",
      date_from    = input$date_from,
      date_to      = input$date_to,
      pitcher_hand = input$pill_pitcher_hand %||% "All",
      count_state  = input$pill_count_state  %||% "All",
      pitch_result = input$pill_pitch_result %||% "All",
      contact_type = input$pill_contact_type %||% "All",
      sd_ev        = input$sd_ev,
      sd_pitchvelo = input$sd_pitchvelo,
      pitch_type   = input$pill_pitch_type %||% "All"
    ))
  })
  
  observeEvent(input$reset_filters, { applied_filters(list()) })
  observeEvent(input$selected_player, { applied_filters(list()) })
  
  # ---- The filtered player dataset every non-scouting tab reads ----
  player_filtered <- reactive({
    req(input$selected_player)
    df <- active_data() %>% filter(Batter == input$selected_player)
    f  <- applied_filters()
    if (length(f) == 0) return(df)
    
    # ---- GLOBAL: date ----
    if (length(f$date_from) == 1 && !is.na(f$date_from))
      df <- df %>% filter(as.Date(Date) >= f$date_from)
    if (length(f$date_to) == 1 && !is.na(f$date_to))
      df <- df %>% filter(as.Date(Date) <= f$date_to)
    
    # ---- GLOBAL: pitcher hand ----
    if (!("All" %in% f$pitcher_hand)) {
      want <- if ("RHP" %in% f$pitcher_hand) "Right" else "Left"
      df <- df %>% filter(PitcherThrows == want)
    }
    
    # ---- GLOBAL: count ----
    if (!("All" %in% f$count_state)) {
      cs <- f$count_state
      mask <- rep(FALSE, nrow(df))
      if ("Ahead"    %in% cs) mask <- mask | (df$Strikes <  df$Balls)
      if ("Even"     %in% cs) mask <- mask | (df$Strikes == df$Balls)
      if ("Behind"   %in% cs) mask <- mask | (df$Strikes >  df$Balls)
      if ("2-strike" %in% cs) mask <- mask | (df$Strikes == 2)
      mask[is.na(mask)] <- FALSE
      df <- df[mask, ]
    }
    
    # ---- SWING + CONTACT: pitch result ----
    if (f$tab %in% c("swing_decisions","contact") &&
        !("All" %in% f$pitch_result) && length(f$pitch_result) > 0) {
      pr <- f$pitch_result
      mask <- rep(FALSE, nrow(df))
      if ("In play out" %in% pr) mask <- mask | (df$PitchCall == "InPlay" & df$is_hit == 0)
      if ("In play hit" %in% pr) mask <- mask | (df$PitchCall == "InPlay" & df$is_hit == 1)
      if ("Whiff"       %in% pr) mask <- mask | (df$PitchCall == "StrikeSwinging")
      if ("Foul"        %in% pr) mask <- mask | (df$PitchCall %in% c("FoulBall","FoulBallFieldable","FoulBallNotFieldable"))
      if ("Take"        %in% pr) mask <- mask | (df$PitchCall %in% c("StrikeCalled","BallCalled","BallinDirt","BallIntentional","AutomaticBall","HitByPitch"))
      mask[is.na(mask)] <- FALSE
      df <- df[mask, ]
    }
    
    # ---- SWING ONLY: EV + pitch velo sliders ----
    if (f$tab == "swing_decisions") {
      if (!is.null(f$sd_ev))
        df <- df %>% filter(is.na(ExitSpeed) | (ExitSpeed >= f$sd_ev[1] & ExitSpeed <= f$sd_ev[2]))
      if (!is.null(f$sd_pitchvelo))
        df <- df %>% filter(is.na(RelSpeed) | (RelSpeed >= f$sd_pitchvelo[1] & RelSpeed <= f$sd_pitchvelo[2]))
    }
    
    # ---- CONTACT ONLY: contact type ----
    if (f$tab == "contact" &&
        !("All" %in% f$contact_type) && length(f$contact_type) > 0) {
      ct <- f$contact_type
      A  <- df$Angle
      mask <- rep(FALSE, nrow(df))
      if ("GB" %in% ct) mask <- mask | (A <= 10)
      if ("LD" %in% ct) mask <- mask | (A > 10 & A < 25)
      if ("FB" %in% ct) mask <- mask | (A >= 25 & A < 50)
      if ("PO" %in% ct) mask <- mask | (A >= 50)
      mask[is.na(mask)] <- FALSE
      df <- df[mask, ]
    }
    
    if (f$tab %in% c("swing_decisions","contact") && !("All" %in% f$pitch_type)) {
      keep <- unlist(PT_ABBR_MAP[f$pitch_type], use.names = FALSE)
      df <- df %>% filter(TaggedPitchType %in% keep)
    }
    
    df
  })
  
  # Filter panel swaps per tab
  output$ui_filter_panel <- renderUI({ filter_panel_ui("overview") })
  
  observeEvent(input$active_tab, {
    applied_filters(list())
    output$ui_filter_panel <- renderUI({ filter_panel_ui(input$active_tab) })
  })
  
  # Tab content
  player_team <- reactive({
    req(input$selected_player)
    df <- active_data() %>% filter(Batter == input$selected_player)
    if (nrow(df) == 0) return("")
    team <- df %>% count(BatterTeamName) %>% slice_max(n, n = 1) %>% pull(BatterTeamName)
    if (length(team) == 0 || is.na(team[1])) return("")
    as.character(team[1])
  })
  
  output$ui_tab_content <- renderUI({
    tab <- input$active_tab %||% "overview"
    
    header <- if (tab != "scouting") {
      tags$div(
        style = glue("margin-bottom:18px; padding-bottom:14px; border-bottom:1px solid {HAWKS_BORDER};"),
        tags$div(style = glue("font-size:22px; font-weight:800; color:{HAWKS_DARK}; line-height:1;"),
                 input$selected_player),
        tags$div(style = glue("font-size:13px; color:{HAWKS_GRAY}; margin-top:4px;"),
                 player_team())
      )
    }
    
    tagList(
      header,
      switch(tab,
             "overview"        = tab_overview(),
             "swing_decisions" = tab_swing_decisions(),
             "contact"         = tab_contact(),
             "scouting"        = tab_scouting(),
             "model"           = tab_model(),
             "catcher_framing" = tab_catcher_framing(),
             "strength"        = tab_strength(),
             tab_overview()
      )
    )
  })
  
  # ============================================================
  # Plot rendering
  # ============================================================
  
  
  #OVERVIEW TAB =================================
  output$gt_batter_summary <- render_gt({
    req(input$selected_player)
    df <- player_filtered()
    req(nrow(df) > 0)
    batter_summary(df, input$selected_player)
  })
  
  output$plot_percentiles <- renderPlot({
    req(input$selected_player)
    df <- player_filtered()
    req(nrow(df) > 0)
    batter_percentiles(df, input$selected_player, percentile_ref)
  }, bg = "white")
  
  output$plot_spray_overview <- renderPlotly({
    req(input$selected_player)
    df <- player_filtered()
    req(nrow(df) > 0)
    spray_chart(df, input$selected_player)
  })
  
  
  #SWING DEC TAB ===================================
  output$plot_zone_boxes <- renderPlot({
    req(input$selected_player)
    plot_zone_boxes(player_filtered(), input$selected_player)
  }, bg = "white")
  
  discipline_tabs <- reactive({
    req(input$selected_player)
    discipline_tables(
      player_filtered(), input$selected_player,
      baseline_df     = sd_baselines,
      reverse_metrics = c("SwStr%","CSW%","O-Swing%", "F-Strike%", "CStr%")
    )
  })
  
  output$gt_discipline <- render_gt({ discipline_tabs()$discipline })
  output$gt_zones      <- render_gt({ discipline_tabs()$zones })
  
  observeEvent(input$selected_player, {
    applied_filters(list())
    output$ui_filter_panel <- renderUI({ filter_panel_ui(input$active_tab %||% "overview") })
  })
  
  #QUALITY OF CONTACT TAB ===================================
  output$gt_xstats <- render_gt({
    df <- player_filtered()
    req(nrow(df) > 0)
    xstats_table(df, input$selected_player, league_data = college_ref())
  })
  
  output$gt_batted_ball <- render_gt({
    df <- player_filtered()
    req(nrow(df) > 0)
    batted_ball_table(df, input$selected_player, league_data = college_ref())
  })
  
  output$plot_ev_la_polar <- renderPlot({
    req(input$selected_player)
    plot_ev_la(player_filtered(), input$selected_player)
  }, bg = "white")
  
  output$plot_ev_density <- renderPlot({
    req(input$selected_player)
    plot_ev_density(player_filtered(), input$selected_player, league_data = college_ref())
  }, bg = "white")
  
  output$plot_xwoba_heatmap <- renderPlot({
    req(input$selected_player)
    xwoba_heatmap(player_filtered(), input$selected_player)
  }, bg = "white")
  
  output$plot_ev_heatmap <- renderPlot({
    req(input$selected_player)
    ev_heatmap(player_filtered(), input$selected_player)
  }, bg = "white")
  
  output$ui_player_info <- renderUI({
    req(input$selected_player)
    tags$div(style=glue("font-size:12px;line-height:1.9;color:#374151;"),
             tags$div(style=glue("font-size:15px;font-weight:700;color:{HAWKS_DARK};margin-bottom:8px;"),
                      input$selected_player),
             tags$div(style=glue("display:grid;grid-template-columns:auto 1fr;gap:4px 12px;"),
                      tags$span(style=glue("color:{HAWKS_GRAY};"),"Position"), tags$span("\u2014"),
                      tags$span(style=glue("color:{HAWKS_GRAY};"),"Bats"),     tags$span("\u2014"),
                      tags$span(style=glue("color:{HAWKS_GRAY};"),"School"),   tags$span("\u2014"),
                      tags$span(style=glue("color:{HAWKS_GRAY};"),"Class"),    tags$span("\u2014")
             )
    )
  })
  
  output$ui_scouting_notes <- renderUI({
    placeholder_panel("Scouting notes", "Connect to Google Drive / notes source")
  })
  
  
  #SCOUTING / LEADERBOARD TAB ===================================
  
  # Pitch-level subset -> re-aggregate
  lb_agg <- reactive({
    no_group   <- "All" %in% (input$pill_lb_pitch_group %||% "All")
    full_speed <- is.null(input$lb_relspeed) ||
      (input$lb_relspeed[1] <= floor(RELSPEED_RANGE[1]) &&
         input$lb_relspeed[2] >= ceiling(RELSPEED_RANGE[2]))
    full_stuff <- is.null(input$lb_stuff) ||
      (input$lb_stuff[1] <= floor(STUFF_RANGE[1]) &&
         input$lb_stuff[2] >= ceiling(STUFF_RANGE[2]))
    no_date    <- (length(input$lb_date_from) != 1 || is.na(input$lb_date_from)) &&
      (length(input$lb_date_to)   != 1 || is.na(input$lb_date_to))
    
    if (no_group && full_speed && full_stuff && no_date) return(lb_agg_full)
    
    df <- college_ref()
    
    pg <- input$pill_lb_pitch_group %||% "All"
    if (!("All" %in% pg) && length(pg) > 0)
      df <- df %>% filter(PitchGroupLB %in% pg)
    
    if (!is.null(input$lb_relspeed))
      df <- df %>% filter(is.na(RelSpeed) |
                            (RelSpeed >= input$lb_relspeed[1] & RelSpeed <= input$lb_relspeed[2]))
    
    if (!is.null(input$lb_stuff))
      df <- df %>% filter(is.na(stuff_plus) |
                            (stuff_plus >= input$lb_stuff[1] & stuff_plus <= input$lb_stuff[2]))
    
    if (length(input$lb_date_from) == 1 && !is.na(input$lb_date_from))
      df <- df %>% filter(as.Date(Date) >= input$lb_date_from)
    if (length(input$lb_date_to) == 1 && !is.na(input$lb_date_to))
      df <- df %>% filter(as.Date(Date) <= input$lb_date_to)
    
    validate(need(nrow(df) > 0, "No pitches match the current pitch filters."))
    batter_aggregation(df)
  }) %>% debounce(600)
  
  # Batter-level filters applied to the aggregation
  lb_filtered <- reactive({
    df <- lb_agg()
    
    if (!is.null(input$lb_min_pa))
      df <- df %>% filter(plate_appearances >= input$lb_min_pa)
    
    pos_col <- input$lb_position
    if (!is.null(pos_col) && pos_col != "Any" && pos_col %in% names(college_ref())) {
      pos_tbl <- college_ref() %>%
        group_by(Batter) %>%
        summarise(gp = dplyr::first(.data[[pos_col]]), .groups = "drop")
      df <- df %>%
        left_join(pos_tbl, by = "Batter") %>%
        filter(!is.na(gp), gp >= (input$lb_min_gp %||% 0)) %>%
        select(-gp)
    }
    
    hand <- input$pill_lb_hand %||% "All"
    if (!("All" %in% hand)) {
      want <- if ("RHH" %in% hand) "Right" else "Left"
      df <- df %>% filter(BatterSide == want)
    }
    
    for (mc in LB_METRIC_COLS) {
      lo <- input[[paste0("thr_", mc, "_min")]]
      hi <- input[[paste0("thr_", mc, "_max")]]
      if (length(lo) == 1 && !is.na(lo)) df <- df %>% filter(.data[[mc]] >= lo)
      if (length(hi) == 1 && !is.na(hi)) df <- df %>% filter(.data[[mc]] <= hi)
    }
    
    df
  })
  
  # Step 1: column picker
  output$lb_column_picker <- renderUI({
    checkboxGroupInput(
      "lb_cols", NULL,
      choices  = setNames(LB_METRIC_COLS, LB_LABELS[LB_METRIC_COLS]),
      selected = LB_DEFAULT_COLS,
      inline   = TRUE
    )
  })
  
  lb_shown_cols <- reactive({
    c(LB_ID_COLS, input$lb_cols %||% LB_DEFAULT_COLS)
  })
  
  # Step 2: thresholds for shown numeric columns
  output$lb_threshold_builder <- renderUI({
    cols <- intersect(input$lb_cols %||% LB_DEFAULT_COLS, LB_METRIC_COLS)
    if (length(cols) == 0)
      return(tags$div(style = glue("color:{HAWKS_GRAY};font-size:12px;"),
                      "Add columns above to set thresholds."))
    tags$div(style = "display:flex; flex-wrap:wrap; gap:10px;",
             lapply(cols, function(mc) {
               tags$div(style = glue("border:1px solid {HAWKS_BORDER}; border-radius:6px; padding:6px 8px;"),
                        tags$div(style = glue("font-size:10px; font-weight:700; color:{HAWKS_GRAY}; text-transform:uppercase;"),
                                 LB_LABELS[[mc]]),
                        tags$div(style = "display:flex; gap:4px; margin-top:3px;",
                                 numericInput(paste0("thr_", mc, "_min"), NULL, value = NA, width = "70px"),
                                 numericInput(paste0("thr_", mc, "_max"), NULL, value = NA, width = "70px")
                        )
               )
             })
    )
  })
  
  # Leaderboard table
  output$lb_table <- renderDT({
    df <- lb_filtered()
    cols <- intersect(lb_shown_cols(), names(df))
    df <- df %>% select(all_of(cols))
    
    display <- df
    names(display) <- LB_LABELS[names(display)]
    
    pct_show <- intersect(LB_PCT_COLS,  cols)
    dec_show <- intersect(LB_DEC3_COLS, cols)
    ev_show  <- intersect(LB_EV_COLS,   cols)
    
    dt <- datatable(
      display, rownames = FALSE, class = "compact stripe hover",
      options = list(pageLength = 25, scrollX = TRUE)
    )
    if (length(pct_show)) dt <- dt %>% formatPercentage(LB_LABELS[pct_show], 1)
    if (length(dec_show)) dt <- dt %>% formatRound(LB_LABELS[dec_show], 3)
    if (length(ev_show))  dt <- dt %>% formatRound(LB_LABELS[ev_show], 1)
    dt
  }, server = FALSE)
  
  
  #CATCHER FRAMING TAB ===================================
  
  cf_active_data <- reactive({
    sel <- input$cf_season %||% "2026"
    if (sel == "combined") {
      framing_combined
    } else {
      framing_season %>%
        filter(season == as.numeric(sel))
    }
  })
  
  observe({
    catchers <- framing_combined %>%
      { if (!is.null(input$cf_zone_conf) && input$cf_zone_conf != "All")
        filter(., umpire_conference == input$cf_zone_conf)
        else . } %>%
      arrange(Catcher) %>%
      pull(Catcher)
    
    updateSelectInput(session, "cf_catcher",
                      choices  = catchers,
                      selected = catchers[1])
  })
  
  output$cf_leaderboard_table <- renderDT({
    
    df <- cf_active_data()
    
    conf <- input$cf_conf %||% "All"
    if (conf != "All") df <- df %>% filter(umpire_conference == conf)
    
    sort_col <- input$cf_sort %||% "runs_saved"
    df <- df %>%
      arrange(desc(.data[[sort_col]])) %>%
      mutate(Rank = row_number())
    
    if (isTRUE(input$cf_show_throws)) {
      df <- df %>%
        left_join(
          throw_stats %>%
            select(Catcher, avg_pop_time, avg_throw_speed, avg_exchange, n_throws),
          by = "Catcher"
        ) %>%
        select(
          Rank, Catcher,
          Team          = CatcherTeam,
          Conference    = umpire_conference,
          Pitches       = called_pitches,
          `Fr. Strikes` = framing_strikes,
          `Rate/1K`     = framing_strikes_per_1000,
          `Runs Saved`  = runs_saved,
          `Pop Time`    = avg_pop_time,
          `Velo`        = avg_throw_speed,
          `Exchange`    = avg_exchange,
          `SB Att.`     = n_throws
        )
    } else {
      df <- df %>%
        select(
          Rank, Catcher,
          Team          = CatcherTeam,
          Conference    = umpire_conference,
          Pitches       = called_pitches,
          `Fr. Strikes` = framing_strikes,
          `Rate/1K`     = framing_strikes_per_1000,
          `Runs Saved`  = runs_saved
        )
    }
    
    df <- df %>%
      mutate(
        `Fr. Strikes` = round(`Fr. Strikes`, 1),
        `Rate/1K`     = round(`Rate/1K`,     1),
        `Runs Saved`  = round(`Runs Saved`,  1)
      )
    
    datatable(
      df,
      rownames  = FALSE,
      selection = "none",
      options   = list(
        pageLength = 25,
        scrollX    = TRUE,
        dom        = "lftip",
        columnDefs = list(
          list(className = "dt-center", targets = "_all")
        )
      )
    ) %>%
      formatStyle(
        "Runs Saved",
        background = styleInterval(c(0), c("#9ecae1", "#fc8d59")),
        color      = "black"
      )
  })
  
  output$cf_stats_box <- renderUI({
    
    req(input$cf_catcher)
    
    framing <- framing_combined %>%
      filter(Catcher == input$cf_catcher)
    
    throws <- throw_stats %>%
      filter(Catcher == input$cf_catcher)
    
    if (nrow(framing) == 0) return(NULL)
    
    rv_color <- if (framing$runs_saved[1] >= 0) HAWKS_BLUE else "#dc2626"
    
    framing_rows <- tagList(
      tags$div(
        style = glue("font-size:10px; font-weight:700; text-transform:uppercase;
                      letter-spacing:.08em; color:{HAWKS_GRAY}; margin:10px 0 6px;"),
        "Framing"
      ),
      tags$table(
        style = "width:100%; font-size:12px;",
        tags$tr(
          tags$td("Called Pitches"),
          tags$td(format(framing$called_pitches[1], big.mark = ","),
                  style = "text-align:right; font-weight:700;")
        ),
        tags$tr(
          tags$td("Framing Strikes"),
          tags$td(round(framing$framing_strikes[1], 1),
                  style = "text-align:right; font-weight:700;")
        ),
        tags$tr(
          tags$td("Rate per 1,000"),
          tags$td(round(framing$framing_strikes_per_1000[1], 1),
                  style = "text-align:right; font-weight:700;")
        ),
        tags$tr(
          tags$td("Runs Saved"),
          tags$td(round(framing$runs_saved[1], 1),
                  style = glue("text-align:right; font-weight:700; color:{rv_color};"))
        )
      )
    )
    
    if (nrow(throws) > 0) {
      throw_rows <- tagList(
        tags$div(
          style = glue("font-size:10px; font-weight:700; text-transform:uppercase;
                        letter-spacing:.08em; color:{HAWKS_GRAY}; margin:12px 0 6px;"),
          "Throwing — 2B Only"
        ),
        tags$table(
          style = "width:100%; font-size:12px;",
          tags$tr(
            tags$td("Pop Time"),
            tags$td(throws$avg_pop_time[1],
                    style = "text-align:right; font-weight:700;")
          ),
          tags$tr(
            tags$td("Velo (mph)"),
            tags$td(throws$avg_throw_speed[1],
                    style = "text-align:right; font-weight:700;")
          ),
          tags$tr(
            tags$td("Exchange"),
            tags$td(throws$avg_exchange[1],
                    style = "text-align:right; font-weight:700;")
          ),
          tags$tr(
            tags$td("SB Attempts"),
            tags$td(throws$n_throws[1],
                    style = "text-align:right; font-weight:700;")
          )
        )
      )
    } else {
      throw_rows <- tagList(
        tags$div(
          style = glue("font-size:10px; font-weight:700; text-transform:uppercase;
                        letter-spacing:.08em; color:{HAWKS_GRAY}; margin:12px 0 6px;"),
          "Throwing — 2B Only"
        ),
        tags$p("No throwing data available",
               style = glue("font-size:11px; color:{HAWKS_GRAY}; font-style:italic;"))
      )
    }
    
    tagList(
      tags$hr(style = glue("border-color:{HAWKS_BORDER}; margin:10px 0;")),
      tags$div(
        style = glue("font-size:14px; font-weight:700; color:{HAWKS_DARK};"),
        framing$Catcher[1]
      ),
      tags$div(
        style = glue("font-size:11px; color:{HAWKS_GRAY}; margin-top:2px;"),
        framing$CatcherTeam[1], " · ", framing$umpire_conference[1]
      ),
      framing_rows,
      throw_rows
    )
  })
  
  output$cf_zone_plot <- renderPlot({
    
    req(input$cf_catcher)
    
    stats <- framing_combined %>%
      filter(Catcher == input$cf_catcher)
    
    if (nrow(stats) == 0) return(NULL)
    
    plot_catcher_zone_app(
      catcher_name  = stats$Catcher[1],
      catcher_team  = stats$CatcherTeam[1],
      model_pitches = stats$called_pitches[1],
      total_rv      = stats$runs_saved[1],
      season_filter = input$cf_zone_season %||% "2026"
    )
    
  }, bg = "white")
  
  # STRENGTH OF PITCHING TAB ===================================
  output$sop_rv_table <- render_gt({
    req(input$selected_player)
    sop_table(input$selected_player, "rv")
  })
  
  output$sop_xw_table <- render_gt({
    req(input$selected_player)
    sop_table(input$selected_player, "xw")
  })
  
  output$sop_shift_pitch <- renderPlot({
    req(input$selected_player)
    if (!exists("CURVES_pitch")) return(sop_missing_plot("CURVES_pitch not loaded"))
    tryCatch(batter_shift_plot(input$selected_player, "pitching_plus"),
             error = function(e) sop_missing_plot(conditionMessage(e)))
  }, bg = "white")
  
  output$sop_shift_pitcher <- renderPlot({
    req(input$selected_player)
    if (!exists("CURVES_pitcher")) return(sop_missing_plot("CURVES_pitcher not loaded"))
    tryCatch(batter_shift_plot(input$selected_player, "pitcher_pitchingplus"),
             error = function(e) sop_missing_plot(conditionMessage(e)))
  }, bg = "white")
  
  output$sop_per_pitch <- renderPlot({
    req(input$selected_player)
    if (!exists("pop_rv")) return(sop_missing_plot("pop_rv not loaded"))
    df <- college_ref()
    if (!all(c("pitching_plus","mean_DRE") %in% names(df)))
      return(sop_missing_plot("college data missing pitching_plus / mean_DRE"))
    tryCatch(batter_per_pitch_plot(input$selected_player, df),
             error = function(e) sop_missing_plot(conditionMessage(e)))
  }, bg = "white")
  
  output$sop_per_pitcher <- renderPlot({
    req(input$selected_player)
    if (!exists("pop_xwoba")) return(sop_missing_plot("pop_xwoba not loaded"))
    df <- college_ref()
    if (!all(c("Pitcher","pitching_plus","pitcher_pitchingplus","xwOBA","mean_DRE") %in% names(df)))
      return(sop_missing_plot("college data missing required columns"))
    tryCatch(batter_per_pitcher_plot(input$selected_player, df),
             error = function(e) sop_missing_plot(conditionMessage(e)))
  }, bg = "white")
  
}


# ============================================================
# Output
# ============================================================
shinyApp(ui, server)