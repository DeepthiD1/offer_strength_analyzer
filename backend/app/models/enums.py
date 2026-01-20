"""Shared enumerations for offer inputs."""

from enum import StrEnum


class FinancingType(StrEnum):
    CASH = "cash"
    CONVENTIONAL = "conventional"
    FHA = "fha"
    VA = "va"
    USDA = "usda"
    JUMBO = "jumbo"
    OTHER = "other"


class ContingencyType(StrEnum):
    FINANCING = "financing"
    INSPECTION = "inspection"
    APPRAISAL = "appraisal"
    SALE_OF_HOME = "sale_of_home"
    TITLE = "title"
    OTHER = "other"
