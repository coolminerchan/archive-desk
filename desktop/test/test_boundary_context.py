"""Original gameplay headers and request bodies must survive an archive round trip."""
import base64
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import struct
import tempfile
import unittest
from zipfile import ZipFile

from test_capture import capture, parser, proto, codes, frame, pcap, main_data, TOOLKIT
from packet_context import PacketContexts, REQUESTS as LEGACY_REQUESTS, read_contexts
from boundary_context import CODES, REQUESTS, MAX_RECORDS


def encoded(name, message, *, compressed=False, extra_header=b''):
    raw = message.SerializeToString()
    wire = bytes(parser.cramjam.snappy.compress_raw(raw)) if compressed else raw
    head = proto.PacketHead(msg_id=codes[name], packet_id=31, seq_id=702,
                            body_len=len(wire), flag=int(compressed), total_pack_count=3)
    header = head.SerializeToString() + extra_header
    return struct.pack('>H', len(header)) + header + wire


class BoundaryContextTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.context = PacketContexts()
        self.serial = 0

    def add(self, name, message=None, *, sid=0, packet_id=31, wire=None):
        self.serial += 1
        if wire is None:
            wire = frame(name, message or getattr(proto, name)(), packet_id=packet_id,
                         seq_id=700 + self.serial)
        packets, tail = parser.parse_game_stream(wire)
        self.assertEqual((len(packets), tail), (1, 0))
        packet = packets[0]
        direction = 'c2s' if name in REQUESTS or name in LEGACY_REQUESTS else 's2c'
        stem = f'{self.serial:05}_s{sid}_{direction}_{codes[name]}_{name}'
        self.context.add(proto, name, packet['body'], packet, sid, direction, stem)
        return 'raw/' + stem + '.bin', packet['body'], packet

    def test_selected_message_ids_match_the_supplied_protocol(self):
        self.assertFalse(set(LEGACY_REQUESTS) & set(REQUESTS))
        for name, code in CODES.items():
            with self.subTest(name=name):
                self.assertEqual(codes[name], code)
                source, raw, _ = self.add(name)
                self.assertIsNotNone(self.context.match(source, name, raw))

    def test_exact_header_including_unknown_fields_and_compressed_body(self):
        message = proto.AbyssInfoRsp(status=1, in_progress_season_id=9)
        wire = encoded('AbyssInfoRsp', message, compressed=True, extra_header=b'\x98\x06\x7b')
        source, raw, packet = self.add('AbyssInfoRsp', wire=wire)
        row = self.context.match(source, 'AbyssInfoRsp', raw)
        header = wire[:2 + struct.unpack('>H', wire[:2])[0]]
        self.assertEqual(base64.b64decode(row['header_base64']), header)
        self.assertEqual(row['header_sha256'], hashlib.sha256(header).hexdigest())
        self.assertEqual(row['body_sha256'], hashlib.sha256(message.SerializeToString()).hexdigest())
        self.assertEqual(row['decoded_body_len'], len(raw))
        self.assertEqual((row['flag'], row['wire_body_len'], row['total_pack_count']),
                         (1, packet['body_len'], 3))

    def test_reward_ids_are_not_generic_message_ids_and_responses_are_not_guessed(self):
        for reward_id in (1001, 1002, 1101):
            source, raw, _ = self.add('GamePlayRewardReq', proto.GamePlayRewardReq(reward_id=reward_id, num=2))
            self.assertEqual(self.context.match(source, 'GamePlayRewardReq', raw)['request_fields'],
                             dict(reward_id=reward_id, num=2))
        for generic_id in (0, 4, 6, 1001):
            source, raw, _ = self.add('GenericGameAReq', proto.GenericGameAReq(generic_msg_id=generic_id))
            self.assertEqual(self.context.match(source, 'GenericGameAReq', raw)['request_fields'],
                             dict(generic_msg_id=generic_id))
        source, raw, _ = self.add('GamePlayRewardRsp', proto.GamePlayRewardRsp(status=1))
        row = self.context.match(source, 'GamePlayRewardRsp', raw)
        self.assertIsNone(row['request_fields'])
        self.assertIsNone(row['observed_fields'])
        source, raw, _ = self.add('GenericGameARsp', proto.GenericGameARsp(status=1))
        self.assertEqual(self.context.match(source, 'GenericGameARsp', raw)['observed_fields'],
                         dict(generic_msg_id=0))

    def test_connections_families_and_repeated_ids_remain_separate_without_pairing(self):
        for sid, name, message in [(0, 'GamePlayRewardReq', proto.GamePlayRewardReq(reward_id=1001)),
                                   (1, 'GamePlayRewardReq', proto.GamePlayRewardReq(reward_id=1002)),
                                   (0, 'TreasureBoxOpenReq', proto.TreasureBoxOpenReq(treasure_box_index=7)),
                                   (0, 'GamePlayRewardReq', proto.GamePlayRewardReq(reward_id=1101)),
                                   (1, 'GamePlayRewardRsp', proto.GamePlayRewardRsp(status=1))]:
            self.add(name, message, sid=sid, packet_id=5)
        rows = self.context.document()['boundary_records']
        self.assertEqual(len(rows), 5)
        self.assertEqual(len({r['connection_id'] for r in rows}), 2)
        self.assertEqual({r['family'] for r in rows}, {'GamePlayReward', 'TreasureBoxOpen'})
        self.assertTrue(all('paired_source' not in row and 'request_source' not in row for row in rows))
        self.context.mark_incomplete(0)
        self.assertTrue(all(r['connection_incomplete'] == (r['stream_id'] == 0)
                            for r in self.context.document()['boundary_records']))

    def test_signed_request_fields_and_guide_classification_preserve_zero(self):
        source, raw, _ = self.add('TreasureBoxPickupReq', proto.TreasureBoxPickupReq(pick_index=-1))
        self.assertEqual(self.context.match(source, 'TreasureBoxPickupReq', raw)['request_fields']['pick_index'], -1)
        source, raw, _ = self.add('TutorialReq', proto.TutorialReq(tutorial_id=0, tutorial_name='local guide'))
        self.assertEqual(self.context.match(source, 'TutorialReq', raw)['request_fields'], {'tutorial_id': 0})
        self.assertEqual(proto.TutorialReq.FromString(raw).tutorial_name, 'local guide')

    def test_missing_original_header_is_not_fabricated_for_old_archives(self):
        packet = dict(msg_id=1424, packet_id=8, seq_id=1, decompress_err=None)
        self.context.add(proto, 'PosterIllustrationListRsp', b'\x08\x01', packet, 0, 's2c',
                         '00001_s0_s2c_1424_PosterIllustrationListRsp')
        self.assertFalse(self.context.boundary.records)
        self.assertNotIn('boundary_records', self.context.document())

    def test_failed_decompression_and_decode_keep_unclassified_raw_evidence(self):
        # Invalid snappy bytes happen to be a valid Generic request with ID 4.
        raw = b'\x08\x04'
        head = proto.PacketHead(msg_id=2301, packet_id=3, body_len=len(raw), flag=1).SerializeToString()
        source, body, _ = self.add('GenericGameAReq', wire=struct.pack('>H', len(head)) + head + raw)
        row = self.context.match(source, 'GenericGameAReq', body)
        self.assertTrue(row['decode_error'])
        self.assertIsNone(row['request_fields'])
        name = 'GamePlayRewardReq'
        head = proto.PacketHead(msg_id=codes[name], packet_id=3, body_len=1).SerializeToString()
        source, body, _ = self.add(name, wire=struct.pack('>H', len(head)) + head + b'\xff')
        self.assertTrue(self.context.match(source, name, body)['decode_error'])

    def test_tampered_header_metadata_body_and_request_classification_are_rejected(self):
        source, raw, _ = self.add('GamePlayRewardReq', proto.GamePlayRewardReq(reward_id=1001))
        document = self.context.document()
        mutations = [('packet_id', 99), ('header_base64', '!!!!'), ('header_sha256', '0' * 64),
                     ('family', 'TreasureBoxOpen'), ('connection_id', 'other:s0'),
                     ('source', 'raw/../outside.bin'), ('request_fields', {'reward_id': True, 'num': 0})]
        for key, value in mutations:
            altered = deepcopy(document)
            altered['boundary_records'][0][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                PacketContexts(altered)
        with self.assertRaises(ValueError):
            self.context.match(source, 'GamePlayRewardReq', raw + b'\x08\x02')
        altered = deepcopy(document)
        altered['boundary_records'][0]['request_fields']['reward_id'] = 1002
        with self.assertRaises(ValueError):
            PacketContexts(altered).match(source, 'GamePlayRewardReq', raw)

    def test_duplicate_sources_unknown_versions_null_and_bounded_records_are_rejected(self):
        self.add('AbyssInfoRsp')
        document = self.context.document()
        for key, value in [('boundary_schema_version', 2), ('boundary_schema_version', True),
                           ('boundary_records', None),
                           ('boundary_records', document['boundary_records'] * 2),
                           ('boundary_records', document['boundary_records'] * (MAX_RECORDS + 1))]:
            altered = deepcopy(document)
            altered[key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                PacketContexts(altered)

    def test_legacy_document_shape_and_records_are_unchanged(self):
        self.add('FriendReq', proto.FriendReq(type=3))
        before = self.context.document()
        self.assertEqual(set(before), {'schema_version', 'kind', 'capture_scope', 'records'})
        self.add('GamePlayRewardReq', proto.GamePlayRewardReq(reward_id=1001))
        after = self.context.document()
        self.assertEqual(after['records'], before['records'])
        self.assertEqual(after['schema_version'], 1)

    def test_missing_archive_sources_are_rejected_and_moved_garden_raw_is_not_referenced(self):
        source, raw, _ = self.add('SceneDataNotice')
        archive = self.root / 'missing.zip'
        with ZipFile(archive, 'w') as output:
            output.writestr('packet-context.json', json.dumps(self.context.document()))
        with self.assertRaisesRegex(ValueError, '不存在'):
            read_contexts(archive, archive=True)
        self.context.write(self.root)
        self.assertEqual(json.loads((self.root / 'packet-context.json').read_text())['boundary_records'], [])

    def test_pcap_export_and_reopen_preserve_every_selected_raw_and_original_header(self):
        first, later = main_data(987650001), main_data(987650001)
        later.level = 2
        messages = [
            ('PlayerMainDataReq', proto.PlayerMainDataReq()), ('PlayerMainDataRsp', first),
            ('TutorialReq', proto.TutorialReq(tutorial_id=91)), ('TutorialRsp', proto.TutorialRsp(status=1)),
            ('AcceptQuestReq', proto.AcceptQuestReq(quest_id=17)), ('AcceptQuestRsp', proto.AcceptQuestRsp(status=1)),
            ('QuestNotice', proto.QuestNotice(status=1)),
            ('GamePlayRewardReq', proto.GamePlayRewardReq(reward_id=1001, num=1)),
            ('GamePlayRewardReq', proto.GamePlayRewardReq(reward_id=1002, num=1)),
            ('GamePlayRewardRsp', proto.GamePlayRewardRsp(status=1)),
            ('GenericSceneBReq', proto.GenericSceneBReq(generic_msg_id=4)),
            ('GenericSceneBRsp', proto.GenericSceneBRsp(status=1)),
            ('PosterIllustrationListReq', proto.PosterIllustrationListReq()),
            ('PosterIllustrationListRsp', proto.PosterIllustrationListRsp(status=1)),
            ('PosterIllustrationRewardReq', proto.PosterIllustrationRewardReq(poster_illustration_id=10)),
            ('PosterIllustrationRewardRsp', proto.PosterIllustrationRewardRsp(status=1)),
            ('AbyssInfoReq', proto.AbyssInfoReq()), ('AbyssInfoRsp', proto.AbyssInfoRsp(status=1)),
            ('RiddleStateUpdateReq', proto.RiddleStateUpdateReq(riddle_id=2, is_win=True)),
            ('RiddleStateUpdateRsp', proto.RiddleStateUpdateRsp(status=1)),
            ('TreasureBoxOpenReq', proto.TreasureBoxOpenReq(treasure_box_index=31)),
            ('TreasureBoxOpenRsp', proto.TreasureBoxOpenRsp(status=1)),
            ('TreasureBoxPickupReq', proto.TreasureBoxPickupReq(box_index=31, pick_index=-1)),
            ('TreasureBoxPickupRsp', proto.TreasureBoxPickupRsp(status=1)),
            ('PackNotice', proto.PackNotice()), ('PlayerMainDataRsp', later),
            ('PlayerLoginReq', proto.PlayerLoginReq()), ('GetWeaponReq', proto.GetWeaponReq()),
        ]
        payloads, expected = [], {}
        for index, (name, message) in enumerate(messages):
            wire = frame(name, message, packet_id=30 + index // 2, seq_id=1000 + index)
            direction = int(name.endswith('Req'))
            payloads.append((direction, wire, 0))
            if name in CODES:
                expected[(codes[name], 1000 + index)] = wire[:2 + struct.unpack('>H', wire[:2])[0]]
        source = self.root / 'boundary.pcap'
        pcap(source, payloads)
        original_sha = hashlib.sha256(source.read_bytes()).hexdigest()
        first_result = capture.analyze(source, self.root / 'first', TOOLKIT)
        archive_path = Path(first_result['account_zip'])
        zip_sha = hashlib.sha256(archive_path.read_bytes()).hexdigest()
        with ZipFile(archive_path) as archive:
            self.assertIsNone(archive.testzip())
            raws = {n: archive.read(n) for n in archive.namelist() if n.startswith('raw/')}
            self.assertFalse(any('PlayerLoginReq' in n or 'GetWeaponReq' in n for n in raws))
            self.assertEqual(sum('PlayerMainDataRsp' in n for n in raws), 2)
            context = json.loads(archive.read('packet-context.json'))
            self.assertEqual(len(context['boundary_records']), len(expected))
            for row in context['boundary_records']:
                self.assertEqual(base64.b64decode(row['header_base64']), expected[(row['msg_id'], row['seq_id'])])
                self.assertEqual(row['body_sha256'], hashlib.sha256(raws[row['source']]).hexdigest())
        second_result = capture.analyze(archive_path, self.root / 'second', TOOLKIT)
        with ZipFile(second_result['account_zip']) as archive:
            self.assertIsNone(archive.testzip())
            self.assertEqual({n: archive.read(n) for n in archive.namelist() if n.startswith('raw/')}, raws)
            self.assertEqual(json.loads(archive.read('packet-context.json')), context)
        self.assertEqual(hashlib.sha256(archive_path.read_bytes()).hexdigest(), zip_sha)
        self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(), original_sha)


if __name__ == '__main__':
    unittest.main()
