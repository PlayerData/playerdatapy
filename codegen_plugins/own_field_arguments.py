"""ariadne-codegen plugin: keep a type's own field arguments over its interface's.

ariadne-codegen lets an interface's field replace the implementing type's field
of the same name, so arguments the type adds are dropped: for example
``Segment.segmentParticipations(limit, offset)`` is generated with the
argument-less ``SegmentInterface.segmentParticipations``. Custom field
generation has no plugin hook, so this patches the generator until upstream
fixes it.
"""

from __future__ import annotations

from typing import Union

from ariadne_codegen.client_generators.custom_fields import CustomFieldsGenerator
from ariadne_codegen.plugins.base import Plugin
from graphql import (
    GraphQLField,
    GraphQLInterfaceType,
    GraphQLObjectType,
    GraphQLSchema,
)


def _combined_fields_preferring_own(
    self: CustomFieldsGenerator,
    definition: Union[GraphQLObjectType, GraphQLInterfaceType],
) -> dict[str, GraphQLField]:
    fields = dict(definition.fields.items())
    for interface in getattr(definition, "interfaces", []):
        for name, field in interface.fields.items():
            fields.setdefault(name, field)
    return fields


class OwnFieldArgumentsPlugin(Plugin):
    def __init__(self, schema: GraphQLSchema, config_dict: dict) -> None:
        super().__init__(schema, config_dict)
        CustomFieldsGenerator._get_combined_fields = _combined_fields_preferring_own
