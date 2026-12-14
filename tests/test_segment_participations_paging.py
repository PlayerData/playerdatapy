from graphql import print_ast

from playerdatapy.custom_fields import (
    SegmentFields,
    SegmentParticipationFields,
    UserSegmentFields,
)


class TestSegmentParticipationsPaging:
    """segmentParticipations takes limit/offset on segments, but not on
    SegmentInterface. The type's own arguments must survive codegen."""

    def test_segment_participations_pages(self):
        field = SegmentFields.segment_participations(limit=5, offset=10).fields(
            SegmentParticipationFields.id
        )

        query = print_ast(field.to_ast(0))
        variables = field.get_formatted_variables()

        assert "segmentParticipations(limit: $limit_0, offset: $offset_0)" in query
        assert variables["limit_0"]["value"] == 5
        assert variables["offset_0"]["value"] == 10

    def test_user_segment_participations_pages(self):
        field = UserSegmentFields.segment_participations(limit=5, offset=10).fields(
            SegmentParticipationFields.id
        )

        query = print_ast(field.to_ast(0))

        assert "segmentParticipations(limit: $limit_0, offset: $offset_0)" in query
