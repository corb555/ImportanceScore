CATEGORY_TIER_SCHEMA = {
    'type': 'dict', 'required': True, 'schema': {
        'tier_id': {'type': 'integer', 'required': True},
        'minimum': {'type': 'number', 'required': True},
    }
}

GEOTIER_CONFIG_SCHEMA = {
    'config_type': {'type': 'string', 'required': True, 'allowed': ["GeoTierConfig"]},
    'id_column': {'type': 'string', 'required': True},
    'score_column': {'type': 'string', 'required': True}, 'classification': {
        'type': 'string', 'required': False, 'default': 'percentile',
        'allowed': ['percentile', 'score']
    }, 'output_tier_column': {'type': 'string', 'required': True},
    'output_raw_tier_column': {'type': 'string', 'required': True},
    'spatial_separation': {'type': 'boolean', 'required': False, 'default': True},
    'default_tier_id': {'type': 'integer', 'required': False, 'default': 0},
    'ignore_scores_below': {'type': 'float', 'required': False, 'default': 0.0},
    'approximate_distance': {'type': 'boolean', 'required': False, 'default': False},
    'density_modifier': {'type': 'float', 'required': False, 'default': 1.0},
    'tiers': {'type': 'list', 'required': True, 'schema': CATEGORY_TIER_SCHEMA},
}

# Schema for Model config
#
# The model config owns all preprocessing and scoring behavior. Common preprocessing
# stays at the top level so switching between WLM, RFR, or another predictor does
# not change the feature preparation path. Model-specific settings live under the
# block named for that model.
WLM_FEATURE_SCHEMA = {
    'type': 'dict', 'schema': {
        'coefficient': {'type': 'number', 'required': True},
    }
}

MODEL_CONFIG_SCHEMA = {
    'config_type': {'type': 'string', 'required': True, 'allowed': ["ModelConfig"]},

    'anomaly_group_key': {'type': 'string', 'required': False},

    'model': {
        'type': 'string', 'required': True,
        'allowed': ['WLM', 'RFR', 'GBT', 'LOGR', 'SVM', 'SVR', 'LR']
    },

    'id_column': {'type': 'string', 'required': True},
    'name_column': {'type': 'string', 'required': True},
    'regressor_target': {'type': 'string', 'required': True},
    'base_score_column': {'type': 'string', 'required': False},

    # Output naming used by scoring/prediction.
    'score_key': {'type': 'string', 'required': True},
    #'output_tag': {'type': 'string', 'required': True},

    # WLM-specific scoring configuration.
    'WeightedLinearModel': {
        'type': 'dict', 'required': False, 'schema': {
            'features': {
                'type': 'dict', 'required': True, 'valuesrules': WLM_FEATURE_SCHEMA,
            }, 'intercept': {'type': 'number', 'required': False, 'default': 0.0},
            'max_contribution': {'type': 'number', 'required': False, 'nullable': True},
            'verbose': {'type': 'boolean', 'required': False},
        }
    },

    # Optional model-specific sklearn parameter blocks. These are intentionally
    # permissive because sklearn estimator parameter sets differ by model and may
    # evolve independently of this schema.
    'rfr': {'type': 'dict', 'required': False}, 'gbt': {'type': 'dict', 'required': False},
    'logr': {'type': 'dict', 'required': False}, 'svm': {'type': 'dict', 'required': False},
    'svr': {'type': 'dict', 'required': False}, 'lr': {'type': 'dict', 'required': False},

    'scaling': {
        'type': 'dict', 'required': False, 'schema': {
            'min': {'type': 'number', 'required': True},
            'max': {'type': 'number', 'required': True},
        }
    },

    'text_weight_columns': {
        'type': 'list', 'schema': {'type': 'string'}, 'required': False, 'default': []
    }, 'one_hot_columns': {
        'type': 'list', 'schema': {'type': 'string'}, 'required': False, 'default': []
    }, 'fillna': {
        'type': 'dict', 'required': False, 'valuesrules': {'type': ['number', 'string', 'boolean']}
    }, 'conditional_adjustment': {
        'type': 'dict', 'required': False, 'default': {}
    }, 'ignore_columns': {
        'type': 'list', 'schema': {'type': 'string'}, 'required': False, 'default': []
    }, 'output_columns': {
        'type': 'list', 'schema': {'type': 'string'}, 'required': True
    },

    'feature_interactions': {
        'type': 'list', 'required': False, 'schema': {
            'type': 'dict', 'schema': {
                'output_column': {'type': 'string', 'required': True}, 'input_columns': {
                    'type': 'list', 'schema': {'type': 'string'}, 'required': True
                }, 'method': {
                    'type': 'string', 'allowed': ['logical_or'], 'required': True
                }
            }
        }
    },

    'derived_features': {
        'type': 'list', 'required': False, 'default': [], 'schema': {
            'type': 'dict', 'schema': {
                'output_column': {'type': 'string', 'required': True}, 'input_columns': {
                    'type': 'list', 'schema': {'type': 'string'}, 'required': True, 'minlength': 2,
                    'maxlength': 2
                }, 'method': {
                    'type': 'string', 'allowed': ['add', 'subtract', 'multiply', 'divide'],
                    'required': True
                }, 'zero_division': {'type': 'number', 'required': False, 'nullable': True},
            }
        }
    },

    'clip_outliers': {
        'type': 'dict', 'required': False, 'valuesrules': {
            'type': 'dict', 'schema': {
                'method': {
                    'type': 'string', 'allowed': ['IQR', 'threshold'], 'required': True
                }, 'factor': {'type': 'number', 'required': False, 'default': 1.5},
                'min': {'type': 'number', 'required': False},
                'max': {'type': 'number', 'required': False},
            }
        }
    },

    'scaler': {
        'type': 'dict', 'required': False, 'valuesrules': {
            'type': 'string',
            'allowed': ['standard', 'minmax', 'robust', 'power', 'sublinear', 'quantile', 'none']
        }
    },

    'smoothing': {
        'type': 'dict', 'required': False, 'schema': {
            'method': {'type': 'string', 'allowed': ['sigmoid', 'none'], 'required': True},
            'midpoint': {'type': 'number', 'required': False},
            'steepness': {'type': 'number', 'required': False}
        }
    }
}

FEATURE_DEFINITION_SCHEMA = {
    'type': 'dict', 'schema': {
        # Extraction representation used by ExtractOSM.
        'mode': {
            'type': 'string', 'required': True, 'allowed': ['value', 'asis', 'presence', 'score'],
        },
    }
}

FEATURES_CONFIG_SCHEMA = {
    'config_type': {'type': 'string', 'required': True, 'allowed': ["Features"]},

    # OSM extraction/classification rules that determine which source records and
    # base columns become part of the category feature table.
    'osm_filter': {'type': 'dict', 'required': True},
    'id_column': {'type': 'string', 'required': True},

    'require_name': {
        'type': 'boolean', 'required': False, 'default': True
    },

    'debug_ids': {
        'type': 'list', 'schema': {'type': 'integer'}, 'required': False,
    },

    # External enrichment files merged into the canonical feature CSV.
    'enrichment': {
        'type': 'list', 'required': False, 'schema': {
            'type': 'dict', 'schema': {
                'file_suffix': {'type': 'string', 'required': True}, 'columns': {
                    'type': 'list', 'required': True, 'schema': {'type': 'string'}
                }
            }
        }
    },

    # Canonical feature-table columns. Feature construction owns this list;
    # coefficients and other scoring policy belong in MODEL_CONFIG_SCHEMA.
    'features': {
        'type': 'list', 'required': True, 'schema': {
            'type': 'dict', 'keysrules': {'type': 'string'},
            'valuesrules': FEATURE_DEFINITION_SCHEMA,
        }
    },

    'style': {'type': 'string', 'required': False},
}

# Transitional alias for callers that still import the old constant name.
# The config itself must now declare config_type: Features.
# TODO remove old name
CLASSIFICATION_SCHEMA = FEATURES_CONFIG_SCHEMA

TEXT_WEIGHTS_SCHEMA = {
    "text_weights": {
        "type": "list", "required": True, "schema": {
            "type": "dict", "schema": {
                "weight": {"type": "integer", "required": True},
                "description": {"type": "string", "required": True, "empty": False}, "contains": {
                    "type": "list", "required": False, "schema": {"type": "string", "empty": False}
                }, "match": {
                    "type": "list", "required": False, "schema": {"type": "string", "empty": False}
                },
            },
        },
    }
}
