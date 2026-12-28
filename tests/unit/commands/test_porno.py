import shutil
from pathlib import Path

import httpx
import pytest

from bot.data.media.whatsapp_media import WHATSAPP_VIDEO_MAX_BYTES
from bot.domain.commands.adult.porno import PornoCommand
from bot.domain.models.contents.message import Buffer, ImageContent, TextContent, VideoContent
from tests.factories.command_data import GroupCommandDataFactory
from tests.wiring import wired

FFMPEG = 'bot.infrastructure.outside.child_process.asyncio.create_subprocess_exec'
AUTH_URL = 'https://api.redgifs.com/v2/auth/temporary'
SEARCH_URL = 'https://api.redgifs.com/v2/gifs/search'
VIDEO_URL = 'https://media.redgifs.com/Clip-mobile.mp4'


@pytest.fixture
def command():
    return wired(PornoCommand)


class TestMatches:
    @pytest.mark.parametrize(
        ('text', 'expected'),
        [
            (', porno', True),
            (',porno', True),
            (', PORNO', True),
            (', porno pes', True),
            (', porno pés show dm', True),
            (', porno show', True),
            (', porno dm', True),
            ('  , porno  ', True),
            (',porn', True),
            (', porn gay', True),
            ('porno', False),
            ('hello', False),
        ],
    )
    def test_matches(self, command, text, expected):
        assert command.parser.matches(text) is expected


@pytest.fixture
def redgifs(respx_mock):
    respx_mock.get(AUTH_URL).mock(return_value=httpx.Response(200, json={'token': 't'}))
    respx_mock.get(VIDEO_URL).mock(return_value=httpx.Response(200, content=b'm4v'))

    def search_returns(kind: int):
        def answer(request):
            tag = request.url.params['tags']
            item = {'type': kind, 'tags': [tag], 'niches': [], 'urls': {'sd': VIDEO_URL}}
            return httpx.Response(200, json={'gifs': [item], 'pages': 1})

        return respx_mock.get(url__startswith=SEARCH_URL).mock(side_effect=answer)

    return search_returns


@pytest.mark.usefixtures('fake_remux')
class TestCategory:
    @pytest.mark.anyio
    async def test_sends_the_remuxed_video_of_the_category(self, command, redgifs):
        redgifs(1)

        messages = await command.run(GroupCommandDataFactory.build(text=', porno pes'))

        assert isinstance(messages[0].content, VideoContent)
        assert isinstance(messages[0].content.source, Buffer)
        assert messages[0].content.source.data == b'isom'

    @pytest.mark.anyio
    async def test_sends_the_video_without_mentions(self, command, redgifs):
        redgifs(1)

        messages = await command.run(GroupCommandDataFactory.build(text=', porno pes'))

        assert 'mentions' not in messages[0].to_dict()['content']

    @pytest.mark.anyio
    async def test_sends_an_image_when_the_item_is_one(self, command, redgifs):
        redgifs(2)

        messages = await command.run(GroupCommandDataFactory.build(text=', porno pes'))

        assert isinstance(messages[0].content, ImageContent)

    @pytest.mark.anyio
    async def test_searches_the_tag_behind_the_category(self, command, redgifs):
        search = redgifs(1)

        await command.run(GroupCommandDataFactory.build(text=', porno ruiva'))

        assert search.calls[0].request.url.params['tags'] == 'Redhead'

    @pytest.mark.anyio
    async def test_ignores_accents_and_case(self, command, redgifs):
        search = redgifs(1)

        await command.run(GroupCommandDataFactory.build(text=', porno Pés'))

        assert search.calls[0].request.url.params['tags'] == 'Feet'

    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('term', 'tag'),
        [('pé', 'Feet'), ('loiras', 'Blonde'), ('lésbica', 'Lesbian'), ('gays', 'Gay')],
    )
    async def test_knows_a_category_in_the_singular_and_the_plural(
        self, command, redgifs, term, tag
    ):
        search = redgifs(1)

        await command.run(GroupCommandDataFactory.build(text=f', porno {term}'))

        assert search.calls[0].request.url.params['tags'] == tag

    @pytest.mark.anyio
    async def test_show_flag_disables_view_once(self, command, redgifs):
        redgifs(1)

        messages = await command.run(GroupCommandDataFactory.build(text=', porno pes show'))

        assert messages[0].content.view_once is False

    @pytest.mark.anyio
    async def test_searches_a_term_outside_the_categories(self, command, redgifs):
        search = redgifs(1)

        await command.run(GroupCommandDataFactory.build(text=', porno Cachorro Quente'))

        assert search.calls[0].request.url.params['tags'] == 'cachorro quente'

    @pytest.mark.anyio
    async def test_searches_the_term_reduced_to_letters_and_digits(self, command, redgifs):
        search = redgifs(1)

        await command.run(GroupCommandDataFactory.build(text=', porno Pão-de-Queijo!! 69'))

        assert search.calls[0].request.url.params['tags'] == 'pao de queijo 69'

    @pytest.mark.anyio
    async def test_refuses_a_minors_term_split_by_an_invisible_character(self, command, redgifs):
        search = redgifs(1)

        messages = await command.run(GroupCommandDataFactory.build(text=', porno te\u200ben'))

        assert messages[0].content.text == 'Essa busca não rola 🚫'
        assert search.call_count == 0

    @pytest.mark.anyio
    async def test_refuses_a_minors_term_in_fullwidth_letters(self, command, redgifs):
        search = redgifs(1)
        fullwidth_teen = '\uff54\uff45\uff45\uff4e'

        messages = await command.run(
            GroupCommandDataFactory.build(text=f', porno {fullwidth_teen}')
        )

        assert messages[0].content.text == 'Essa busca não rola 🚫'
        assert search.call_count == 0

    @pytest.mark.anyio
    async def test_refuses_a_term_pointing_to_minors(self, command, redgifs):
        search = redgifs(1)

        messages = await command.run(GroupCommandDataFactory.build(text=', porno novinha'))

        assert messages[0].content.text == 'Essa busca não rola 🚫'
        assert search.call_count == 0


class TestByReference:
    @pytest.fixture
    def command(self, tmp_path):
        return wired(PornoCommand, spool=tmp_path)

    @pytest.fixture
    def ffmpeg(self, mocker):
        # Copies the file as a remux would, without its bytes passing through Python.
        def run(*args, **_kwargs):
            shutil.copyfile(args[args.index('-i') + 1], args[-1])
            process = mocker.AsyncMock(returncode=0)
            process.communicate.return_value = (b'', b'')
            return process

        return mocker.patch(FFMPEG, side_effect=run)

    @staticmethod
    def _data(cap: int | None):
        return GroupCommandDataFactory.build(text=', porno pes', reply_media_max_bytes=cap)

    @pytest.mark.anyio
    async def test_leaves_the_video_in_the_spool_unread(
        self, command, redgifs, ffmpeg, mocker, tmp_path
    ):
        redgifs(1)
        read = mocker.spy(Path, 'read_bytes')

        [message] = await command.run(self._data(WHATSAPP_VIDEO_MAX_BYTES))

        read.assert_not_called()
        assert message.content.source.path.parent == tmp_path

    @pytest.mark.anyio
    async def test_sends_the_video_inline_when_the_platform_sets_no_cap(
        self, command, redgifs, ffmpeg
    ):
        redgifs(1)

        [message] = await command.run(self._data(None))

        assert message.content.source.data == b'm4v'


class TestRealPorn:
    LISTING_HTML = """
<div class="thumb-block">
    <a href="/video.abc123/first-video">video 1</a>
</div>
<div class="thumb-block">
    <a href="/video.def456/second-video">video 2</a>
</div>
"""
    VIDEO_HTML = """
<html>
<head>
<title>Test Video - XVIDEOS.COM</title>
<meta property="og:image" content="https://thumbs.example.com/og.jpg" />
</head>
<body>
<script>setVideoUrlLow('https://cdn.example.com/low.mp4')</script>
<script>setVideoUrlHigh('https://cdn.example.com/high.mp4')</script>
</body>
</html>
"""
    AGE_GATED_HTML = """
<html>
<head><title>Test Video - XVIDEOS.COM</title></head>
<body>
<script type="application/ld+json">
{
"@context": "https://schema.org",
"@type": "VideoObject",
"contentUrl": "https://cdn.example.com/sd.mp4?secure=abc==,123",
"thumbnailUrl": ["https://thumbs.example.com/ld.jpg"]
}
</script>
<script>xv.age_go.init()</script>
</body>
</html>
"""

    @pytest.mark.anyio
    async def test_returns_video_on_success(self, command, respx_mock):
        data = GroupCommandDataFactory.build(text=', porno')
        respx_mock.get(url__startswith='https://www.xvideos.com/').mock(
            side_effect=[
                httpx.Response(200, text=self.LISTING_HTML),
                httpx.Response(200, text=self.VIDEO_HTML),
            ]
        )
        messages = await command.run(data)

        assert len(messages) == 1
        assert isinstance(messages[0].content, VideoContent)
        assert messages[0].content.source.url == 'https://cdn.example.com/low.mp4'
        assert messages[0].content.caption == 'Test Video'

    @pytest.mark.anyio
    async def test_names_the_page_preview_as_the_thumbnail(self, command, respx_mock):
        respx_mock.get(url__startswith='https://www.xvideos.com/').mock(
            side_effect=[
                httpx.Response(200, text=self.LISTING_HTML),
                httpx.Response(200, text=self.VIDEO_HTML),
            ]
        )

        messages = await command.run(GroupCommandDataFactory.build(text=', porno'))

        assert messages[0].content.thumbnail_url == 'https://thumbs.example.com/og.jpg'

    @pytest.mark.anyio
    async def test_names_the_json_ld_preview_when_the_page_is_age_gated(self, command, respx_mock):
        respx_mock.get(url__startswith='https://www.xvideos.com/').mock(
            side_effect=[
                httpx.Response(200, text=self.LISTING_HTML),
                httpx.Response(200, text=self.AGE_GATED_HTML),
            ]
        )

        messages = await command.run(GroupCommandDataFactory.build(text=', porno'))

        assert messages[0].content.thumbnail_url == 'https://thumbs.example.com/ld.jpg'

    @pytest.mark.anyio
    async def test_sends_the_video_when_the_page_has_no_preview(self, command, respx_mock):
        page = "<html><body><script>setVideoUrlLow('https://cdn.example.com/low.mp4')</script>"
        respx_mock.get(url__startswith='https://www.xvideos.com/').mock(
            side_effect=[
                httpx.Response(200, text=self.LISTING_HTML),
                httpx.Response(200, text=page),
            ]
        )

        messages = await command.run(GroupCommandDataFactory.build(text=', porno'))

        assert messages[0].content.source.url == 'https://cdn.example.com/low.mp4'
        assert messages[0].content.thumbnail_url is None

    @pytest.mark.anyio
    async def test_draws_a_random_video_when_the_term_has_no_letters(self, command, respx_mock):
        listing = respx_mock.get(url__startswith='https://www.xvideos.com/').mock(
            side_effect=Exception('Connection error')
        )

        await command.run(GroupCommandDataFactory.build(text=', porno 🍆💦'))

        assert listing.call_count == 1

    @pytest.mark.anyio
    async def test_returns_error_message_on_failure(self, command, respx_mock):
        data = GroupCommandDataFactory.build(text=', porno')
        respx_mock.get(url__startswith='https://www.xvideos.com/').mock(
            side_effect=Exception('Connection error')
        )
        messages = await command.run(data)

        assert len(messages) == 1
        assert isinstance(messages[0].content, TextContent)
        assert 'molhadinho' in messages[0].content.text

    @pytest.mark.anyio
    async def test_sends_the_content_url_when_the_page_is_age_gated(self, command, respx_mock):
        data = GroupCommandDataFactory.build(text=', porno')
        respx_mock.get(url__startswith='https://www.xvideos.com/').mock(
            side_effect=[
                httpx.Response(200, text=self.LISTING_HTML),
                httpx.Response(200, text=self.AGE_GATED_HTML),
            ]
        )

        messages = await command.run(data)

        assert messages[0].content.source.url == 'https://cdn.example.com/sd.mp4?secure=abc==,123'

    @pytest.mark.anyio
    async def test_raises_when_no_video_links(self, command, respx_mock):
        data = GroupCommandDataFactory.build(text=', porno')
        respx_mock.get(url__startswith='https://www.xvideos.com/').mock(
            return_value=httpx.Response(200, text='<html><body>No videos</body></html>')
        )
        messages = await command.run(data)

        assert len(messages) == 1
        assert isinstance(messages[0].content, TextContent)

    @pytest.mark.anyio
    async def test_raises_when_no_video_url_extracted(self, command, respx_mock):
        data = GroupCommandDataFactory.build(text=', porno')
        respx_mock.get(url__startswith='https://www.xvideos.com/').mock(
            side_effect=[
                httpx.Response(200, text=self.LISTING_HTML),
                httpx.Response(
                    200,
                    text='<html><head><title>No URL</title></head><body></body></html>',
                ),
            ]
        )
        messages = await command.run(data)

        assert len(messages) == 1
        assert isinstance(messages[0].content, TextContent)
