"""Settings with a number."""

from dataclasses import dataclass

from homeassistant.components.number import (
    NumberDeviceClass,
    NumberEntity,
    NumberEntityDescription,
    NumberMode,
)
from homeassistant.const import EntityCategory, UnitOfPower, UnitOfTime

from .const import CONF_CYCLE_WAIT, CONF_POLL_INTERVAL
from .entity import EasySmartDescription, EasySmartEntity, platform_setup

PARALLEL_UPDATES = 1


@dataclass(frozen=True, kw_only=True)
class EasySmartNumberDescription(EasySmartDescription, NumberEntityDescription):
    """A setting with a number."""

    entity_category: EntityCategory | None = EntityCategory.CONFIG
    mode: NumberMode | None = NumberMode.BOX
    native_step: float | None = 1


def _recovery(
    key: str, field: str, low: int, high: int, unit: str | None = UnitOfTime.SECONDS
) -> EasySmartNumberDescription:
    return EasySmartNumberDescription(
        key=key,
        table="poe_recovery_ports",
        field=field,
        method="set_poe_recovery_port",
        native_min_value=low,
        native_max_value=high,
        native_unit_of_measurement=unit,
    )


def _option(key: str, table: str, low: int) -> EasySmartNumberDescription:
    return EasySmartNumberDescription(
        key=key,
        table=table,
        per_port=False,
        native_min_value=low,
        native_max_value=3600,
        native_unit_of_measurement=UnitOfTime.SECONDS,
    )


# The ranges are the ones the switch and the library accept.
NUMBERS = (
    EasySmartNumberDescription(
        key="poe_limit",
        table="poe_ports",
        field="limit_w",
        method="set_poe_port",
        device_class=NumberDeviceClass.POWER,
        native_min_value=0.1,
        native_max_value=30,
        native_step=0.1,
        native_unit_of_measurement=UnitOfPower.WATT,
    ),
    _recovery("recovery_startup", "startup_s", 30, 600),
    _recovery("recovery_interval", "interval_s", 10, 120),
    _recovery("recovery_failures", "failure_threshold", 1, 10, None),
    _recovery("recovery_break", "break_s", 3, 120),
)
BUDGET = EasySmartNumberDescription(
    key="poe_budget",
    table="poe_budget",
    field="limit_w",
    method="set_poe_budget",
    device_class=NumberDeviceClass.POWER,
    native_step=0.1,
    native_unit_of_measurement=UnitOfPower.WATT,
)
OPTIONS = (
    _option(CONF_POLL_INTERVAL, "info", 1),
    _option(CONF_CYCLE_WAIT, "poe_ports", 0),
)


class EasySmartNumber(EasySmartEntity, NumberEntity):
    """A setting with a number."""

    entity_description: EasySmartNumberDescription

    @property
    def native_value(self) -> float | None:
        """Return the setting. An automatic limit has no number."""
        return None if self.reported == "auto" else self.reported

    async def async_set_native_value(self, value: float) -> None:
        whole = self.entity_description.native_step == 1
        await self.async_set(int(value) if whole else value)


class EasySmartBudget(EasySmartNumber):
    """The total PoE budget, with the range the switch reports."""

    @property
    def native_min_value(self) -> float:
        budget = self.coordinator.data.poe_budget
        return budget.minimum_w if budget else super().native_min_value

    @property
    def native_max_value(self) -> float:
        budget = self.coordinator.data.poe_budget
        return budget.maximum_w if budget else super().native_max_value


class EasySmartOption(EasySmartEntity, NumberEntity):
    """A setting of the integration itself."""

    entity_description: EasySmartNumberDescription

    @property
    def native_value(self) -> int:
        return self.coordinator.option(self.entity_description.key)

    async def async_set_native_value(self, value: float) -> None:
        entry = self.coordinator.config_entry
        self.hass.config_entries.async_update_entry(
            entry, options={**entry.options, self.entity_description.key: int(value)}
        )
        self.coordinator.apply_poll_interval()
        await self.coordinator.async_request_refresh()


async_setup_entry = platform_setup(
    (EasySmartNumber, NUMBERS), (EasySmartBudget, (BUDGET,)), (EasySmartOption, OPTIONS)
)
