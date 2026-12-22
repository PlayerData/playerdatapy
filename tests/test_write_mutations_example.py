from graphql import OperationType, print_ast

from playerdatapy.custom_fields import (
    AthleteFields,
    CreateSessionPayloadFields,
    DataRecordingFields,
    EdgeFields,
    SessionInterface,
    UpsertDataRecordingsPayloadFields,
    ValidationErrorFields,
)
from playerdatapy.custom_mutations import Mutation
from playerdatapy.enums import SessionTypeEnum
from playerdatapy.gqlclient import Client
from playerdatapy.input_types import (
    MutateSessionAttributes,
    UpsertDataRecordingsAttributes,
)


def build(operation_name, field):
    client = Client(url="http://localhost")
    selections = client._build_selection_set((field,))
    variables = client._combine_variables((field,))
    query = print_ast(
        client._build_operation_ast(
            selections,
            OperationType.MUTATION,
            operation_name,
            client._build_variable_definitions(variables["types"]),
        )
    )
    return query, variables


def test_create_session_example_builds():
    mutation = Mutation.create_session(
        MutateSessionAttributes(
            clubId="CLUB_ID",
            sessionType=SessionTypeEnum.TrainingSession,
            startTime="2026-01-10T10:00:00+00:00",
            endTime="2026-01-10T11:00:00+00:00",
            athleteIds=["ATHLETE_ID"],
        )
    ).fields(
        CreateSessionPayloadFields.session().fields(SessionInterface.id),
        CreateSessionPayloadFields.errors().fields(ValidationErrorFields.full_messages),
    )

    query, variables = build("CreateSession", mutation)

    assert "createSession(attributes: $attributes_0)" in query
    assert variables["types"]["attributes_0"] == "MutateSessionAttributes!"
    sent = variables["values"]["attributes_0"].model_dump(by_alias=True, mode="json")
    assert sent["clubId"] == "CLUB_ID"
    assert sent["sessionType"] == "TrainingSession"


def test_upsert_data_recordings_example_builds():
    mutation = Mutation.upsert_data_recordings(
        session_id="SESSION_ID",
        attributes=[
            UpsertDataRecordingsAttributes(athleteId="ATHLETE_ID", edgeId="EDGE_ID")
        ],
    ).fields(
        UpsertDataRecordingsPayloadFields.data_recordings().fields(
            DataRecordingFields.athlete().fields(AthleteFields.id),
            DataRecordingFields.edge().fields(EdgeFields.id),
        ),
        UpsertDataRecordingsPayloadFields.errors().fields(
            ValidationErrorFields.full_messages
        ),
    )

    query, variables = build("UpsertDataRecordings", mutation)

    assert (
        "upsertDataRecordings(attributes: $attributes_0, sessionId: $sessionId_0)"
        in query
    )
    assert variables["types"]["sessionId_0"] == "ID!"
    sent = [
        a.model_dump(by_alias=True, mode="json")
        for a in variables["values"]["attributes_0"]
    ]
    assert sent == [{"athleteId": "ATHLETE_ID", "edgeId": "EDGE_ID"}]
