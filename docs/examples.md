# Examples

Runnable scripts live in [`examples/`](https://github.com/PlayerData/playerdatapy/tree/main/examples).

## Pydantic (typed) — recommended

`PlayerDataAPI` + generated pydantic models. Type-safe field selection, no raw strings.

```python
from playerdatapy.playerdata_api import PlayerDataAPI

api = PlayerDataAPI(client_id="...", client_secret="...")
```

See [`examples/pydantic/quick_start.py`](https://github.com/PlayerData/playerdatapy/blob/main/examples/pydantic/quick_start.py) and the [`example_use.ipynb`](https://github.com/PlayerData/playerdatapy/blob/main/examples/pydantic/example_use.ipynb) notebook for session details, metrics, and raw-data queries.

## Direct GraphQL

Use `gqlclient.Client` directly when you want full control of the query string.

See [`examples/direct/quick_start.py`](https://github.com/PlayerData/playerdatapy/blob/main/examples/direct/quick_start.py).

## Sessions in last 30 days

End-to-end example: authenticate, build a time-windowed query, execute, print results.

```python
import asyncio
import os
from datetime import datetime, timedelta, timezone

import httpx

from playerdatapy.gqlauth import GraphqlAuth, AuthenticationType
from playerdatapy.gqlclient import Client
from playerdatapy.constants import GRAPHQL_URL

CLIENT_ID = os.environ["CLIENT_ID"]
CLIENT_SECRET = os.environ["CLIENT_SECRET"]
CLUB_ID = os.environ["CLUB_ID"]

auth = GraphqlAuth(
    client_id=CLIENT_ID,
    client_secret=CLIENT_SECRET,
    type=AuthenticationType.CLIENT_CREDENTIALS_FLOW,
)

end = datetime.now(timezone.utc)
start = end - timedelta(days=30)

query = """
query Sessions($clubIdEq: ID!, $startTimeGteq: ISO8601DateTime, $endTimeLteq: ISO8601DateTime) {
  sessions(filter: {
    clubIdEq: $clubIdEq,
    startTimeGteq: $startTimeGteq,
    endTimeLteq: $endTimeLteq
  }) {
    id
    startTime
    sessionParticipations {
      ... on TrainingSessionParticipation {
        athleteMetricSet {
          totalDistanceM
          maxSpeedKph
        }
      }
    }
  }
}
"""

variables = {
    "clubIdEq": CLUB_ID,
    "startTimeGteq": start.isoformat(),
    "endTimeLteq": end.isoformat(),
}


async def main():
    client = Client(
        url=GRAPHQL_URL,
        http_client=httpx.AsyncClient(auth=auth.httpx_auth),
    )
    response = await client.execute(query=query, variables=variables)
    sessions = client.get_data(response)["sessions"]
    for s in sessions:
        print(s["id"], s["startTime"])


asyncio.run(main())
```

For the typed/pydantic equivalent, see [`examples/pydantic/quick_start.py`](https://github.com/PlayerData/playerdatapy/blob/main/examples/pydantic/quick_start.py).

## Create a session and attach data

Writing data takes two mutations: `createSession` creates the session record, then `upsertDataRecordings` attaches each athlete's data recording to it.

!!! warning "Mutations write real data"
    These mutations change real data in the account you sign in with. Try them with a test session first,. The IDs below (`CLUB_ID`, `ATHLETE_ID`, `EDGE_ID`) are placeholders for your own.

### 1. Authenticate with the authorisation code flow

Client credentials are read-only and cannot run mutations, so use an authorisation code flow. The signed-in user must also be staff on the club. See [Authentication](auth.md#choosing-a-grant-type) for the flows and how to choose between them.

```python
from playerdatapy.gqlauth import AuthenticationType
from playerdatapy.playerdata_api import PlayerDataAPI

api = PlayerDataAPI(
    client_id="...",
    authentication_type=AuthenticationType.AUTHORISATION_CODE_FLOW_PCKE,
)
```

### 2. Create the session (typed client)

`Mutation.create_session()` takes a `MutateSessionAttributes`. A training session needs a club, a session type, and start and end times. Also pass `athlete_ids`: the next step only attaches data for athletes who are in the session.

```python
from datetime import datetime, timezone

from playerdatapy.custom_fields import (
    CreateSessionPayloadFields,
    SessionInterface,
    ValidationErrorFields,
)
from playerdatapy.custom_mutations import Mutation
from playerdatapy.enums import SessionTypeEnum
from playerdatapy.input_types import MutateSessionAttributes

create_session = Mutation.create_session(
    MutateSessionAttributes(
        clubId="CLUB_ID",
        sessionType=SessionTypeEnum.TrainingSession,
        startTime=datetime(2026, 1, 10, 10, 0, tzinfo=timezone.utc).isoformat(),
        endTime=datetime(2026, 1, 10, 11, 0, tzinfo=timezone.utc).isoformat(),
        athleteIds=["ATHLETE_ID"],
    )
).fields(
    CreateSessionPayloadFields.session().fields(
        SessionInterface.id,
        SessionInterface.start_time,
    ),
    CreateSessionPayloadFields.errors().fields(ValidationErrorFields.full_messages),
)
```

For a match, use `SessionTypeEnum.MatchSession` and also set `matchTypeId` and `periods`. Validation fails without them. Dates are ISO 8601 strings. The other optional inputs are listed in the [schema reference](schema/index.md).

Input names are not checked when you build the model, so a misspelt name is silently dropped. Check the spelling against the schema reference.

### 3. Attach data with `upsertDataRecordings`

`upsertDataRecordings` is on the typed client too, through `Mutation.upsert_data_recordings()`. It takes the session ID and a list of `UpsertDataRecordingsAttributes`, one per athlete. Each needs an `athleteId` and an `edgeId`, the EDGE that recorded the athlete.

!!! warning "Always send `edgeId`"
    The schema marks `edgeId` as optional, but leaving it out removes that athlete's existing recording from the session. The same happens if the EDGE had no owner at the session's start time. When you resend an athlete, send their `edgeId` again.

This script runs steps 2 and 3 in one event loop, reusing `api` and `create_session` from above:

```python
import asyncio

from playerdatapy.custom_fields import (
    AthleteFields,
    DataRecordingFields,
    EdgeFields,
    UpsertDataRecordingsPayloadFields,
)
from playerdatapy.input_types import UpsertDataRecordingsAttributes


def upsert_recordings(session_id):
    return Mutation.upsert_data_recordings(
        session_id=session_id,
        attributes=[
            UpsertDataRecordingsAttributes(athleteId="ATHLETE_ID", edgeId="EDGE_ID"),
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


async def main():
    result = await api.run_mutations("CreateSession", create_session)
    payload = result["createSession"]
    if payload["errors"]:
        raise RuntimeError(payload["errors"])
    session_id = payload["session"]["id"]
    print("Created session", session_id)

    result = await api.run_mutations(
        "UpsertDataRecordings", upsert_recordings(session_id)
    )
    payload = result["upsertDataRecordings"]
    if payload is None:
        raise RuntimeError("No recordings attached")
    if payload["errors"]:
        raise RuntimeError(payload["errors"])
    print("Attached", len(payload["dataRecordings"]), "recordings")


asyncio.run(main())
```

Afterwards, check that `dataRecordings` has one entry for each athlete you sent. The mutation is an upsert: sending the same athlete and EDGE again updates the recording rather than adding a second one.

`upsertDataRecordings` can return `null` with no `errors`. That happens when none of the athletes you send are in the session, or none of their EDGEs were owned at the session's start time, so check for `None` before reading `errors`.

### 4. Direct GraphQL equivalent

The same two calls with `gqlclient.Client` and raw query strings:

```python
import asyncio

import httpx

from playerdatapy.constants import GRAPHQL_URL
from playerdatapy.gqlauth import AuthenticationType, GraphqlAuth
from playerdatapy.gqlclient import Client

CREATE_SESSION = """
mutation CreateSession($attributes: MutateSessionAttributes!) {
  createSession(attributes: $attributes) {
    session { id startTime }
    errors { fullMessages }
  }
}
"""

UPSERT_DATA_RECORDINGS = """
mutation UpsertDataRecordings(
  $sessionId: ID!
  $attributes: [UpsertDataRecordingsAttributes!]!
) {
  upsertDataRecordings(sessionId: $sessionId, attributes: $attributes) {
    dataRecordings { athlete { id } edge { id } }
    errors { fullMessages }
  }
}
"""

auth = GraphqlAuth(
    client_id="...",
    type=AuthenticationType.AUTHORISATION_CODE_FLOW_PCKE,
)


async def main():
    client = Client(
        url=GRAPHQL_URL,
        http_client=httpx.AsyncClient(auth=auth.httpx_auth),
    )

    response = await client.execute(
        query=CREATE_SESSION,
        variables={
            "attributes": {
                "clubId": "CLUB_ID",
                "sessionType": "TrainingSession",
                "startTime": "2026-01-10T10:00:00Z",
                "endTime": "2026-01-10T11:00:00Z",
                "athleteIds": ["ATHLETE_ID"],
            }
        },
    )
    payload = client.get_data(response)["createSession"]
    if payload["errors"]:
        raise RuntimeError(payload["errors"])
    session_id = payload["session"]["id"]

    response = await client.execute(
        query=UPSERT_DATA_RECORDINGS,
        variables={
            "sessionId": session_id,
            "attributes": [{"athleteId": "ATHLETE_ID", "edgeId": "EDGE_ID"}],
        },
    )
    print(client.get_data(response)["upsertDataRecordings"])


asyncio.run(main())
```

### 5. Common errors

| Symptom | Cause | Fix |
|---------|-------|-----|
| `errors[].extensions.permissionError: true` on `createSession` | The token came from the client credentials flow, which cannot write, or the signed-in user is not staff on the club | Use an [authorisation code flow](auth.md#choosing-a-grant-type) and see [Permissions](auth.md#permissions) |
| `200 OK` with `errors` naming a variable or input field | The query or variables don't match the schema | Check names against the [schema reference](schema/index.md) |
| `createSession` returns `session: null` with entries in `errors` | A validation failure, for example a missing club or time, or a match without `matchTypeId` and `periods` | Read `errors[].fullMessages`, fix the input and resend |
| `upsertDataRecordings` returns `null` with no `errors` | None of the athletes are in the session, or none have an EDGE owned at its start time | Pass `athlete_ids` when you create the session, and check each `edgeId` |
| An athlete's recording disappears after `upsertDataRecordings` | The athlete was sent without an `edgeId` | Send `edgeId` every time |

A failed mutation can return `200 OK` with the details in the `errors` array, so check it every time. More in [Errors](errors.md) and the [FAQ](faq.md#can-i-write-or-update-data-mutate-via-the-api).
