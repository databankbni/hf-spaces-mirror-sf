import pandas as pd

# ---------------------------------------------------------------------------
# Ordinal mappings
# ---------------------------------------------------------------------------
generation_mapping = {
    'Gen Z': 0,
    'Millennial': 1,
    'Gen X': 2,
    'Boomer': 3
}
education_level_mapping = {
    'High School': 2,
    'Associate': 3,
    'Bachelor': 0,
    'Master': 1,
    'PhD': 4
}
job_level_mapping = {
    'Junior': 0,
    'Mid': 1,
    'Senior': 2,
    'Lead': 3,
    'Manager': 4,
    'Director': 5,
    'VP': 6
}
ai_tools_proficiency_mapping = {
    'Basic': 0,
    'Intermediate': 1,
    'Advanced': 2
}
ai_displacement_fear_mapping = {
    'Low': 0,
    'Moderate': 1,
    'High': 2
}
work_arrangement_mapping = {
    'Fully Remote': 0,
    'Hybrid (2 days)': 1,
    'Hybrid (3 days)': 2,
    'On-site': 3
}
company_size_mapping = {
    'Startup (<50)': 0,
    'Small (50-200)': 1,
    'Mid (200-1000)': 2,
    'Large (1000-5000)': 3,
    'Enterprise (5000+)': 4
}

# ---------------------------------------------------------------------------
# FIXED top-8 categories, computed once from training data.
# These must stay constant between training and inference.
# ---------------------------------------------------------------------------
TOP8_CATEGORIES = {
    'department': ['Engineering', 'Sales', 'Marketing', 'Operations', 'Finance',
                   'Customer Support', 'HR', 'Data & AI'],
    'job_role': ['Backend Engineer', 'Account Executive', 'DevOps Engineer',
                 'Software Engineer', 'QA Engineer', 'Sales Representative',
                 'Business Dev Rep', 'Sales Manager'],
    'industry': ['Technology', 'Financial Services', 'Healthcare', 'Manufacturing',
                 'Retail', 'Consulting', 'Media & Entertainment', 'Government'],
}

# Derived from grid_search.best_estimator_.named_steps['scaler'].get_feature_names_out().
# Order matters: the ColumnTransformer's "num" block is selected by name (order-safe),
# but "remainder" columns pass through in DataFrame order, and the classifier was fit
# on this exact column order -- so this list must match get_feature_names_out() with
# the num__ / remainder__ prefixes stripped, in the same order.
TRAINING_COLUMNS_LR = [
    'work_arrangement',
    'stock_option_level',
    'company_size',
    'performance_rating',
    'rto_mandate_applied',
    'burnout_score_above_70',
    'monthly_income_under_5k',
    'overtime_hours_above_5',
    'work_life_balance_under_3',
    'job_satisfaction_above_3',
    'age_under_30',
    'num_companies_before_less_than_2',
    'department_Marketing',
    'industry_Healthcare',
]


def engineer_features(X):
    X = X.copy()

    # burnout score features
    X['burnout_score_under_50'] = X['burnout_score'] < 50
    X['burnout_score_above_70'] = X['burnout_score'] > 70

    # monthly income features
    X['monthly_income_under_5k'] = X['monthly_income_usd'] < 5000
    X['monthly_income_above_10k'] = X['monthly_income_usd'] > 10000

    # overtime features
    X['overtime_hours_below_3'] = X['overtime_hours_per_week'] < 3
    X['overtime_hours_above_5'] = X['overtime_hours_per_week'] > 5

    # work_life_balance and job_satisfaction features
    X['work_life_balance_under_3'] = X['work_life_balance'] < 3
    X['job_satisfaction_above_3'] = X['job_satisfaction'] > 3

    # generation feature
    X['is_gen_z'] = X['generation'] == 'Gen Z'
    X['age_under_30'] = X['age'] < 30

    # num_companies_before feature
    X['num_companies_before_less_than_2'] = X['num_companies_before'] < 2

    # commute_distance feature
    X['commute_distance_less_than_8km'] = X['commute_distance_km'] < 8

    return X


def encode_all_features(X):
    """For LR. Uses FIXED top-8 categories + a final reindex so a single-row
    inference request always produces the same columns the model was
    trained on, regardless of which categories are present in that row.

    NOTE: department/industry/gender/marital_status flags are built with
    explicit boolean comparisons rather than pd.get_dummies(drop_first=True).
    get_dummies only creates a dummy column per category ACTUALLY PRESENT in
    the DataFrame -- on a single-row inference request there's only ever one
    category present, so drop_first drops the only column that would exist,
    silently zeroing out that feature regardless of the true value. This
    bug was previously masked (not fixed) by reindex_to_training_columns,
    which fills any missing dummy column with 0 -- so department_Marketing
    and industry_Healthcare always evaluated to 0 no matter what was
    selected, even though the reindex step made the pipeline pass without
    error. Explicit comparisons don't depend on which categories happen to
    appear in the input, so they work correctly on batches AND single rows.
    """
    X = X.copy()

    # Standard OHE -- fine to leave as-is: gender/marital_status dummies are
    # dropped in drop_features_lr regardless of their column names, so this
    # get_dummies quirk has no effect on the final feature set.
    X = pd.get_dummies(X, columns=['gender', 'marital_status'], drop_first=True)

    # High-cardinality OHE using FIXED top-8 lists (not recomputed per call)
    for col, top8 in TOP8_CATEGORIES.items():
        X[col] = X[col].where(X[col].isin(top8), 'Other')

    # Explicit boolean flags for the two category columns whose dummy
    # indicators actually feed the classifier (department_Marketing,
    # industry_Healthcare). Computed directly instead of via get_dummies so
    # they're correct regardless of row count.
    X['department_Marketing'] = (X['department'] == 'Marketing').astype(int)
    X['industry_Healthcare'] = (X['industry'] == 'Healthcare').astype(int)
    X = X.drop(columns=['department', 'industry'])

    X['generation'] = X['generation'].map(generation_mapping).astype(int)
    X['education_level'] = X['education_level'].map(education_level_mapping).astype(int)
    X['job_level'] = X['job_level'].map(job_level_mapping).astype(int)
    X['ai_tools_proficiency'] = X['ai_tools_proficiency'].map(ai_tools_proficiency_mapping).astype(int)
    X['ai_displacement_fear'] = X['ai_displacement_fear'].map(ai_displacement_fear_mapping).astype(int)
    X['work_arrangement'] = X['work_arrangement'].map(work_arrangement_mapping).astype(int)
    X['company_size'] = X['company_size'].map(company_size_mapping).astype(int)

    X_boolean_cols = X.select_dtypes(include=['bool'])
    X[X_boolean_cols.columns] = X_boolean_cols.astype(int)

    return X


def drop_features_lr(X):
    X = X.copy()

    lr_cols_to_keep = [
        'job_satisfaction_above_3',
        'work_life_balance_under_3',
        'burnout_score_above_70',
        'monthly_income_under_5k',
        'num_companies_before_less_than_2',
        'overtime_hours_above_5',
        'age_under_30',
        'work_arrangement',
        'rto_mandate_applied',
        'stock_option_level',
        'company_size',
        'performance_rating',
        'department_Marketing',
        'industry_Healthcare',
    ]

    remaining_cols_to_drop = X.columns.difference(lr_cols_to_keep)
    X = X.drop(columns=remaining_cols_to_drop, errors='ignore')

    return X


def reindex_to_training_columns(X):
    """Guarantees inference-time output always matches the training-time
    column set, filling any missing dummy columns (categories not present
    in this particular request) with 0."""
    if not TRAINING_COLUMNS_LR:
        raise ValueError(
            "TRAINING_COLUMNS_LR is empty -- fill it in from "
            "list(X_train_transformed.columns) before using this pipeline."
        )
    return X.reindex(columns=TRAINING_COLUMNS_LR, fill_value=0)