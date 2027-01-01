"""Readings."""

from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    EntityCategory,
    UnitOfDataRate,
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfPower,
)

from .entity import EasySmartDescription, EasySmartEntity, platform_setup


@dataclass(frozen=True, kw_only=True)
class EasySmartSensorDescription(EasySmartDescription, SensorEntityDescription):
    """A reading."""

    entity_category: EntityCategory | None = EntityCategory.DIAGNOSTIC


def _measurement(
    key: str,
    table: str,
    field: str,
    device_class: SensorDeviceClass,
    unit: str,
    decimals: int,
) -> EasySmartSensorDescription:
    return EasySmartSensorDescription(
        key=key,
        table=table,
        field=field,
        device_class=device_class,
        native_unit_of_measurement=unit,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=decimals,
    )


# The last item is the number of decimals the switch reports.
POWER = (SensorDeviceClass.POWER, UnitOfPower.WATT, 1)

SENSORS = (
    _measurement(
        "link_speed",
        "ports",
        "link_mbps",
        SensorDeviceClass.DATA_RATE,
        UnitOfDataRate.MEGABITS_PER_SECOND,
        0,
    ),
    _measurement("poe_power", "poe_ports", "power_w", *POWER),
    _measurement(
        "poe_voltage",
        "poe_ports",
        "voltage_v",
        SensorDeviceClass.VOLTAGE,
        UnitOfElectricPotential.VOLT,
        1,
    ),
    _measurement(
        "poe_current",
        "poe_ports",
        "current_ma",
        SensorDeviceClass.CURRENT,
        UnitOfElectricCurrent.MILLIAMPERE,
        0,
    ),
    EasySmartSensorDescription(
        key="poe_class", table="poe_ports", field="device_class"
    ),
    EasySmartSensorDescription(key="poe_status", table="poe_ports", field="status"),
    _measurement("poe_used", "poe_budget", "used_w", *POWER),
    _measurement("poe_remaining", "poe_budget", "remaining_w", *POWER),
    *(
        EasySmartSensorDescription(
            key=f"packets_{field}",
            table="counters",
            field=field,
            native_unit_of_measurement="packets",
            state_class=SensorStateClass.TOTAL_INCREASING,
        )
        for field in ("tx_good", "tx_bad", "rx_good", "rx_bad")
    ),
)
CABLE = EasySmartSensorDescription(key="cable_result", table="ports")


class EasySmartSensor(EasySmartEntity, SensorEntity):
    """A reading."""

    entity_description: EasySmartSensorDescription

    @property
    def native_value(self) -> Any:
        return self.reported


class EasySmartCableSensor(EasySmartEntity, SensorEntity):
    """The result of the last cable test."""

    entity_description: EasySmartSensorDescription

    @property
    def native_value(self) -> str | None:
        result = self.coordinator.cable_results.get(self.port)
        return result and result.condition

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return the raw distance. The library does not know its unit."""
        result = self.coordinator.cable_results.get(self.port)
        return result and {"distance": result.distance}


async_setup_entry = platform_setup(
    (EasySmartSensor, SENSORS), (EasySmartCableSensor, (CABLE,))
)
