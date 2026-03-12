import asyncio
import urllib.parse
import struct
import sys
import datetime


class Header:
    size = 9
    def __init__(self, buffer):
        if chr(buffer[0]) != 'F' or chr(buffer[1]) != 'L' or chr(buffer[2]) != 'V' or buffer[3] != 1:
            raise SyntaxError('Invalid FLV header')
        self.signature = chr(buffer[0])+chr(buffer[1])+chr(buffer[2])

    def __repr__(self):
        return f'signature: {self.signature}'

class TagSize:
    size = 4
    def __init__(self, buffer):
        if not buffer:
            raise EOFError
        self.value = struct.unpack('>I', buffer)[0]

    def __repr__(self):
        return f'{self.value}'

class Tag:
    size = 11
    def __init__(self, buffer):
        if not buffer:
            raise EOFError
        self.type = int(buffer[0])
        temp = b'\x00'+buffer[1:4]
        self.data_size = struct.unpack('>I', temp)[0]
        temp = buffer[7:8]+buffer[4:7]
        self.timestamp = struct.unpack('>I', temp)[0]

    def __repr__(self):
        return f'type: {self.type}; size: {self.data_size}; timestamp: {self.timestamp}'


class VideoTag:
    size = 1
    def __init__(self, buffer):
        if not buffer:
            raise EOFError
        value_ = int(buffer[0])
        self.frame_type = (value_ & 0xF0) >> 4
        self.codec_id = value_ & 0x0F

    def __repr__(self):
        return 'keyframe' if self.frame_type == 1 else 'interframe'


async def read_bytes(reader, size):
    res = b''
    while len(res) < size:
        temp = await reader.read(size - len(res))
        if temp:
            res += temp
    return res


async def read_http_headers(reader):
    end_sequence = 0
    while True:
        c = await reader.read(1)
        if c:
            print(chr(c[0]), end='')
            if int(c[0]) == 13 or int(c[0]) == 10:
                end_sequence += 1
            else:
                end_sequence = 0
        if end_sequence == 4:
            break


async def read_flv_header(reader):
    buf = await read_bytes(reader, Header.size)
    if not buf:
        raise EOFError
    print(str(Header(buf)))


async def read_flv_tag(reader):
    buf = await read_bytes(reader, TagSize.size)
    buf = await read_bytes(reader, Tag.size)
    return Tag(buf)


async def read_flv_videotag(reader):
    buf = await read_bytes(reader, VideoTag.size)
    return VideoTag(buf)


async def read_flv_unit(reader, tag):
    await read_bytes(reader, tag.data_size)


async def read_video_flv_unit(reader, tag):
    await read_bytes(reader, tag.data_size - VideoTag.size)


async def print_http_headers(url):
    url = urllib.parse.urlsplit(url)
    reader, writer = await asyncio.open_connection(url.hostname, url.port)

    path = f"{url.path or '/'}"
    path += '?' + url.query if url.query else ''
    query = (
        f"GET {path} HTTP/1.0\r\n"
        f"Host: {url.hostname}\r\n"
        f"\r\n"
    )
    print(query)

    writer.write(query.encode('latin-1'))
    try:
        await read_http_headers(reader)
        await read_flv_header(reader)
    except EOFError:
        writer.close()
        await writer.wait_closed()
        return
    timestamp = None
    dt = datetime.datetime.now()
    while True:
        try:
            tag = await read_flv_tag(reader)
            if tag.type != 9:
                await read_flv_unit(reader, tag)
                continue
            videotag = await read_flv_videotag(reader)
            if not timestamp:
                timestamp = tag.timestamp
            diff_ts = tag.timestamp - timestamp
            if diff_ts < 0:
                diff_ts = 0
            diff_dt = (datetime.datetime.now().timestamp() - dt.timestamp()) * 1000.
            if diff_dt < 0.:
                diff_dt = 0.
            print(f'frame: {str(videotag)}; timestamp: {tag.timestamp}; diff(ms): [ts: {diff_ts}; dt: {int(diff_dt)}]')
            timestamp = tag.timestamp
            dt = datetime.datetime.now()
            await read_video_flv_unit(reader, tag)
        except EOFError:
            break
    writer.close()
    await writer.wait_closed()


if __name__ == '__main__':
    if len(sys.argv) != 2:
        print(f'run {sys.argv[0]} with flv source')
        #sys.exit(1)
        #asyncio.run(print_http_headers('rtsp://admin:123456@10.232.60.143:554/113'))
        asyncio.run(print_http_headers('http://10.200.217.44:2039/rtsp___10.214.20.214_cam_realmonitor_channel_1_subtype_0/live'))
    try:
        asyncio.run(print_http_headers(sys.argv[1]))
    except KeyboardInterrupt as e:
        pass
