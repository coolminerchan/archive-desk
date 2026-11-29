"""Bounded original headers for selected gameplay RPCs; never pair by adjacency.

Stored separately from legacy life/social records inside packet-context.json.
Old readers ignore the optional top-level section and keep their original contract.
"""
import base64
import hashlib
import importlib
import re
import struct

REQUESTS = {
    'PlayerMainDataReq': (1005, ()),
    'PosterIllustrationListReq': (1423, ()),
    'PosterIllustrationRewardReq': (1425, ('poster_illustration_id',)),
    'AbyssInfoReq': (2111, ()),
    'RiddleStateUpdateReq': (1323, ('riddle_id', 'battle_state', 'is_win')),
    'GamePlayRewardReq': (1451, ('reward_id', 'num')),
    'TreasureBoxOpenReq': (1745, ('box_type', 'treasure_box_index', 'loc_type')),
    'TreasureBoxPickupReq': (1747, ('box_type', 'box_index', 'pick_index', 'loc_type')),
    'TutorialReq': (1589, ('tutorial_id',)),
    'AcceptQuestReq': (1723, ('quest_id', 'quest_type')),
    'ClaimQuestRewardReq': (1725, ('quest_id', 'quest_type')),
    'GenericGameAReq': (2301, ('generic_msg_id',)),
    'GenericGameBReq': (2303, ('generic_msg_id',)),
    'GenericSceneAReq': (2305, ('generic_msg_id',)),
    'GenericSceneBReq': (2307, ('generic_msg_id',)),
}
RESPONSES = {
    'PlayerMainDataRsp': 1006,
    'PosterIllustrationListRsp': 1424, 'PosterIllustrationRewardRsp': 1426,
    'AbyssInfoRsp': 2112, 'RiddleStateUpdateRsp': 1324, 'GamePlayRewardRsp': 1452,
    'TreasureBoxOpenRsp': 1746, 'TreasureBoxPickupRsp': 1748,
    'TutorialRsp': 1590, 'AcceptQuestRsp': 1724, 'ClaimQuestRewardRsp': 1726,
    'GenericGameARsp': 2302, 'GenericGameBRsp': 2304,
    'GenericSceneARsp': 2306, 'GenericSceneBRsp': 2308,
}
NOTICES = {'PackNotice': 1400, 'SceneDataNotice': 1016,
           'QuestNotice': 1718,
           'MoonQuestGamePlayRewardNotice': 2742, 'DungeonOpenFinalBoxNotice': 2760}
CODES = {**{name: value[0] for name, value in REQUESTS.items()}, **RESPONSES, **NOTICES}
MAX_RECORDS = 20000


def uint(value):
    return type(value) is int and 0 <= value <= 0xffffffff


def family(name):
    return name[:-3] if name.endswith(('Req', 'Rsp')) else name


def fields(proto, name, raw):
    message = getattr(proto, name).FromString(raw)
    if name in REQUESTS:
        return {key: getattr(message, key) if type(getattr(message, key)) is bool else int(getattr(message, key))
                for key in REQUESTS[name][1]}
    if name.startswith('Generic'):
        return {'generic_msg_id': int(message.generic_msg_id)}
    return None


class BoundaryContexts:
    def __init__(self, scope, records=None):
        self.scope, self.records = scope, {}
        if records is None:
            return
        if not isinstance(records, list) or len(records) > MAX_RECORDS:
            raise ValueError('边界请求上下文超过限制')
        for row in records:
            self.validate(row)
            if row['source'] in self.records:
                raise ValueError('边界请求上下文含重复来源')
            self.records[row['source']] = dict(row)

    def validate(self, row):
        if not isinstance(row, dict) or row.get('message') not in CODES:
            raise ValueError('边界请求上下文包含不支持的协议')
        name = row['message']
        direction = 'c2s' if name in REQUESTS else 's2c'
        if (row.get('direction') != direction or row.get('msg_id') != CODES[name]
                or row.get('family') != family(name)
                or not all(uint(row.get(k)) for k in ('packet_id', 'seq_id', 'stream_id', 'flag', 'wire_body_len', 'total_pack_count', 'decoded_body_len'))
                or row.get('connection_id') != f"{self.scope}:s{row['stream_id']}"
                or type(row.get('connection_incomplete')) is not bool or type(row.get('decode_error')) is not bool
                or not re.fullmatch(rf"raw/\d+_s{row['stream_id']}_{direction}_{CODES[name]}_{name}\.bin", str(row.get('source', '')))):
            raise ValueError('边界请求上下文字段无效')
        if any(not isinstance(row.get(k), str) or not re.fullmatch('[a-f0-9]{64}', row[k])
               for k in ('body_sha256', 'header_sha256')):
            raise ValueError('边界原始证据缺少校验值')
        try:
            encoded = row.get('header_base64')
            if not isinstance(encoded, str) or len(encoded) > 5464:
                raise ValueError()
            header = base64.b64decode(encoded, validate=True)
            if not 2 < len(header) <= 4098 or struct.unpack('>H', header[:2])[0] != len(header) - 2:
                raise ValueError()
            if hashlib.sha256(header).hexdigest() != row['header_sha256']:
                raise ValueError()
            proto = importlib.import_module('net_pb2')
            head = proto.PacketHead.FromString(header[2:])
            if any(int(getattr(head, key)) != row[target] for key, target in
                   (('msg_id', 'msg_id'), ('packet_id', 'packet_id'), ('seq_id', 'seq_id'),
                    ('flag', 'flag'), ('body_len', 'wire_body_len'), ('total_pack_count', 'total_pack_count'))):
                raise ValueError()
        except Exception as exc:
            raise ValueError('边界原始包头与元数据不一致') from exc
        request = row.get('request_fields')
        observed = row.get('observed_fields')
        if name in REQUESTS and not row['decode_error']:
            if not isinstance(request, dict) or set(request) != set(REQUESTS[name][1]):
                raise ValueError('边界请求分类字段无效')
            descriptor = getattr(proto, name).DESCRIPTOR.fields_by_name
            for key, value in request.items():
                field = descriptor[key]
                valid = type(value) is bool if field.type == 8 else type(value) is int and (-(1 << 31) <= value < (1 << 31) if field.type in (5, 14, 15, 17) else 0 <= value <= 0xffffffff)
                if not valid:
                    raise ValueError('边界请求分类数值无效')
        elif request is not None:
            raise ValueError('边界响应或解码失败不能推测请求分类')
        if name.startswith('Generic') and name not in REQUESTS and not row['decode_error']:
            if not isinstance(observed, dict) or set(observed) != {'generic_msg_id'} or not uint(observed['generic_msg_id']):
                raise ValueError('Generic响应分类字段无效')
        elif observed is not None:
            raise ValueError('边界上下文含未支持的响应分类')

    def add(self, proto, name, raw, packet, sid, direction, stem, *, incomplete=False):
        if name not in CODES or direction != ('c2s' if name in REQUESTS else 's2c'):
            return False
        header = packet.get('header_raw')
        if header is None:
            # Never fabricate an original header when reopening a legacy archive.
            return False
        decoded = None
        failed = bool(packet.get('decompress_err'))
        if not failed:
            try:
                decoded = fields(proto, name, raw)
            except Exception:
                failed = True
        head = proto.PacketHead.FromString(header[2:])
        row = dict(source='raw/' + stem + '.bin', message=name, msg_id=packet['msg_id'],
                   family=family(name), packet_id=packet['packet_id'], seq_id=packet['seq_id'],
                   stream_id=sid, connection_id=f'{self.scope}:s{sid}', direction=direction,
                   body_sha256=hashlib.sha256(raw).hexdigest(), decoded_body_len=len(raw),
                   header_base64=base64.b64encode(header).decode('ascii'), header_sha256=hashlib.sha256(header).hexdigest(),
                   flag=int(head.flag), wire_body_len=int(head.body_len), total_pack_count=int(head.total_pack_count),
                   request_fields=decoded if name in REQUESTS and not failed else None,
                   observed_fields=decoded if name not in REQUESTS and not failed else None,
                   connection_incomplete=bool(incomplete), decode_error=failed)
        self.validate(row)
        if len(self.records) >= MAX_RECORDS:
            raise ValueError('边界请求上下文条数超过限制，请缩短本次录制')
        self.records[row['source']] = row
        return True

    def match(self, source, name, raw, incomplete):
        row = self.records.get(source)
        if row is None:
            return None
        if row['message'] != name or row['body_sha256'] != hashlib.sha256(raw).hexdigest() or row['decoded_body_len'] != len(raw):
            raise ValueError('边界上下文与原始协议内容不一致')
        if not row['decode_error']:
            proto = importlib.import_module('net_pb2')
            actual = fields(proto, name, raw)
            expected = row['request_fields'] if name in REQUESTS else row['observed_fields']
            if actual != expected:
                raise ValueError('边界分类与原始协议内容不一致')
        return dict(row, connection_incomplete=row['connection_incomplete'] or row['stream_id'] in incomplete)
