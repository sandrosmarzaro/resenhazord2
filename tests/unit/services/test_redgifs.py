import random

import httpx
import pytest

from bot.data.adult.redgifs_media import RedGifsMedia
from bot.data.media.download_errors import FILE_TOO_LARGE_MESSAGE
from bot.data.media.whatsapp_media import WHATSAPP_VIDEO_MAX_BYTES
from bot.domain.exceptions import (
    DownloadError,
    ExternalServiceError,
    MediaNotFoundError,
    VideoRemuxError,
)
from bot.domain.models.media.download_target import DownloadTarget
from bot.domain.services.adult.redgifs import RedGifs
from bot.domain.services.media.mp4_remux import Mp4Remux
from tests.wiring import wired

AUTH_URL = 'https://api.redgifs.com/v2/auth/temporary'
SEARCH_URL = 'https://api.redgifs.com/v2/gifs/search'
VIDEO = 1
IMAGE = 2


def _item(name: str, kind: int = VIDEO, tags: list[str] | None = None) -> dict:
    return {
        'type': kind,
        'tags': tags or ['Feet'],
        'niches': [],
        'urls': {
            'sd': f'https://media.redgifs.com/{name}-mobile.mp4',
            'hd': f'https://media.redgifs.com/{name}.mp4',
        },
    }


def _page(*items: dict, pages: int = 1) -> httpx.Response:
    return httpx.Response(200, json={'gifs': list(items), 'pages': pages})


@pytest.fixture
def auth_route(respx_mock):
    return respx_mock.get(AUTH_URL).mock(
        return_value=httpx.Response(200, json={'token': 'temporary-token'})
    )


class TestRandomMedia:
    @pytest.mark.anyio
    async def test_returns_the_mobile_url_of_a_video(self, respx_mock, auth_route):
        respx_mock.get(url__startswith=SEARCH_URL).mock(return_value=_page(_item('Clip')))

        media = await wired(RedGifs).random_media('Feet')

        assert media == RedGifsMedia(url='https://media.redgifs.com/Clip-mobile.mp4', is_video=True)

    @pytest.mark.anyio
    async def test_marks_an_image_as_not_a_video(self, respx_mock, auth_route):
        respx_mock.get(url__startswith=SEARCH_URL).mock(
            return_value=_page(_item('Photo', kind=IMAGE))
        )

        media = await wired(RedGifs).random_media('Feet')

        assert media.is_video is False

    @pytest.mark.anyio
    async def test_searches_the_tag_with_the_temporary_token(self, respx_mock, auth_route):
        search = respx_mock.get(url__startswith=SEARCH_URL).mock(
            return_value=_page(_item('A', tags=['Redhead']))
        )

        await wired(RedGifs).random_media('Redhead')

        request = search.calls[0].request
        assert request.url.params['tags'] == 'Redhead'
        assert request.headers['Authorization'] == 'Bearer temporary-token'

    @pytest.mark.anyio
    async def test_reuses_the_token_across_searches(self, respx_mock, auth_route):
        respx_mock.get(url__startswith=SEARCH_URL).mock(return_value=_page(_item('A')))
        redgifs = wired(RedGifs)

        await redgifs.random_media('Feet')
        await redgifs.random_media('Feet')

        assert auth_route.call_count == 1

    @pytest.mark.anyio
    async def test_renews_an_expired_token(self, respx_mock, auth_route):
        respx_mock.get(url__startswith=SEARCH_URL).mock(
            side_effect=[httpx.Response(401), _page(_item('Clip'))]
        )

        media = await wired(RedGifs).random_media('Feet')

        assert auth_route.call_count == 2
        assert media.url == 'https://media.redgifs.com/Clip-mobile.mp4'

    @pytest.mark.anyio
    async def test_asks_only_for_videos_when_told_to(self, respx_mock, auth_route):
        search = respx_mock.get(url__startswith=SEARCH_URL).mock(
            return_value=_page(_item('A', tags=['Sex']))
        )

        await wired(RedGifs).random_media('Sex', video_only=True)

        assert search.calls[0].request.url.params['type'] == 'g'


class TestPages:
    @pytest.mark.anyio
    async def test_starts_from_the_first_page(self, respx_mock, auth_route):
        search = respx_mock.get(url__startswith=SEARCH_URL).mock(return_value=_page(_item('A')))

        await wired(RedGifs).random_media('Feet')

        assert search.calls[0].request.url.params['page'] == '1'

    @pytest.mark.anyio
    async def test_draws_the_page_within_the_pages_the_tag_has(
        self, respx_mock, auth_route, mocker
    ):
        respx_mock.get(url__startswith=SEARCH_URL).mock(return_value=_page(_item('A'), pages=3))
        draw = mocker.patch.object(random, 'randint', return_value=1)

        await wired(RedGifs).random_media('Feet')

        draw.assert_called_once_with(1, 3)

    @pytest.mark.anyio
    async def test_caps_the_draw_at_the_trending_depth(self, respx_mock, auth_route, mocker):
        respx_mock.get(url__startswith=SEARCH_URL).mock(return_value=_page(_item('A'), pages=250))
        draw = mocker.patch.object(random, 'randint', return_value=1)

        await wired(RedGifs).random_media('Feet')

        draw.assert_called_once_with(1, RedGifs.MAX_PAGE)

    @pytest.mark.anyio
    async def test_fetches_the_drawn_page(self, respx_mock, auth_route, mocker):
        search = respx_mock.get(url__startswith=SEARCH_URL).mock(
            side_effect=[_page(_item('First'), pages=3), _page(_item('Third'), pages=3)]
        )
        mocker.patch.object(random, 'randint', return_value=3)

        media = await wired(RedGifs).random_media('Feet')

        assert search.calls[1].request.url.params['page'] == '3'
        assert media.url == 'https://media.redgifs.com/Third-mobile.mp4'

    @pytest.mark.anyio
    async def test_reuses_the_first_page_when_it_is_drawn(self, respx_mock, auth_route, mocker):
        search = respx_mock.get(url__startswith=SEARCH_URL).mock(
            return_value=_page(_item('A'), pages=3)
        )
        mocker.patch.object(random, 'randint', return_value=1)

        await wired(RedGifs).random_media('Feet')

        assert search.call_count == 1

    @pytest.mark.anyio
    async def test_raises_not_found_when_the_tag_has_nothing(self, respx_mock, auth_route):
        respx_mock.get(url__startswith=SEARCH_URL).mock(return_value=_page(pages=0))
        redgifs = wired(RedGifs)

        with pytest.raises(MediaNotFoundError):
            await redgifs.random_media('Xqzvwk')


class TestRelevance:
    @pytest.fixture
    def first_choice(self, mocker):
        # The excluded item comes first, so luck can't hide a broken filter.
        return mocker.patch.object(random, 'choice', side_effect=lambda items: items[0])

    # RedGifs answers a tag it doesn't know with hundreds of unrelated items.
    @pytest.mark.anyio
    async def test_skips_items_without_the_tag(self, respx_mock, auth_route, first_choice):
        respx_mock.get(url__startswith=SEARCH_URL).mock(
            return_value=_page(_item('Other', tags=['Amateur']), _item('Right'))
        )

        media = await wired(RedGifs).random_media('feet')

        assert media.url == 'https://media.redgifs.com/Right-mobile.mp4'

    @pytest.mark.anyio
    async def test_finds_the_words_of_a_search_in_different_tags(self, respx_mock, auth_route):
        item = _item('Clip', tags=['Amateur', 'Redhead'])
        respx_mock.get(url__startswith=SEARCH_URL).mock(return_value=_page(item))

        media = await wired(RedGifs).random_media('redhead amateur')

        assert media.url == 'https://media.redgifs.com/Clip-mobile.mp4'

    @pytest.mark.anyio
    async def test_accepts_the_tag_as_a_niche(self, respx_mock, auth_route):
        item = {**_item('Clip', tags=['Amateur']), 'niches': ['yoga-pants']}
        respx_mock.get(url__startswith=SEARCH_URL).mock(return_value=_page(item))

        media = await wired(RedGifs).random_media('yoga pants')

        assert media.url == 'https://media.redgifs.com/Clip-mobile.mp4'

    @pytest.mark.anyio
    async def test_raises_not_found_when_nothing_has_the_tag(self, respx_mock, auth_route):
        respx_mock.get(url__startswith=SEARCH_URL).mock(
            return_value=_page(_item('Other', tags=['Amateur']))
        )
        redgifs = wired(RedGifs)

        with pytest.raises(MediaNotFoundError):
            await redgifs.random_media('one piece')

    @pytest.mark.anyio
    async def test_falls_back_to_the_first_page_when_the_drawn_one_has_none(
        self, respx_mock, auth_route, mocker
    ):
        respx_mock.get(url__startswith=SEARCH_URL).mock(
            side_effect=[
                _page(_item('First'), pages=3),
                _page(_item('Other', tags=['Amateur']), pages=3),
            ]
        )
        mocker.patch.object(random, 'randint', return_value=3)

        media = await wired(RedGifs).random_media('Feet')

        assert media.url == 'https://media.redgifs.com/First-mobile.mp4'

    @pytest.mark.anyio
    @pytest.mark.parametrize('tag', ['Gay', 'Lesbian', 'Trans'])
    async def test_skips_an_item_redgifs_files_under_another_sexuality(
        self, respx_mock, auth_route, first_choice, tag
    ):
        mislabelled = {**_item('Straight', tags=[tag]), 'sexuality': ['straight']}
        right = {**_item('Right', tags=[tag]), 'sexuality': [tag.lower()]}
        respx_mock.get(url__startswith=SEARCH_URL).mock(return_value=_page(mislabelled, right))

        media = await wired(RedGifs).random_media(tag)

        assert media.url == 'https://media.redgifs.com/Right-mobile.mp4'


class TestMinors:
    @pytest.mark.anyio
    async def test_skips_items_tagged_with_a_minor_term(self, respx_mock, auth_route):
        respx_mock.get(url__startswith=SEARCH_URL).mock(
            return_value=_page(_item('Unsafe', tags=['Feet', 'Teen']), _item('Safe'))
        )

        urls = {(await wired(RedGifs).random_media('Feet')).url for _ in range(10)}

        assert urls == {'https://media.redgifs.com/Safe-mobile.mp4'}

    @pytest.mark.anyio
    async def test_skips_items_in_a_minor_niche(self, respx_mock, auth_route):
        unsafe = {**_item('Unsafe'), 'niches': ['teen-girls']}
        respx_mock.get(url__startswith=SEARCH_URL).mock(return_value=_page(unsafe, _item('Safe')))

        urls = {(await wired(RedGifs).random_media('Feet')).url for _ in range(10)}

        assert urls == {'https://media.redgifs.com/Safe-mobile.mp4'}

    @pytest.mark.anyio
    async def test_raises_when_nothing_safe_is_left(self, respx_mock, auth_route):
        respx_mock.get(url__startswith=SEARCH_URL).mock(
            return_value=_page(_item('Unsafe', tags=['Feet', 'Teen']))
        )
        redgifs = wired(RedGifs)

        with pytest.raises(ExternalServiceError):
            await redgifs.random_media('Feet')


class TestDownload:
    VIDEO_URL = 'https://media.redgifs.com/Clip-mobile.mp4'

    @pytest.fixture
    def video_route(self, respx_mock):
        return respx_mock.get(self.VIDEO_URL).mock(
            return_value=httpx.Response(200, content=b'm4v-mp4')
        )

    @pytest.mark.anyio
    async def test_returns_the_remuxed_video_inline(self, video_route, fake_remux):
        video = await wired(RedGifs).download(self.VIDEO_URL)

        assert video == b'isom'

    @pytest.mark.anyio
    async def test_remuxes_the_downloaded_file(self, video_route, mocker):
        downloaded: list[bytes] = []

        async def remux(source, target):
            downloaded.append(source.read_bytes())
            target.write_bytes(b'isom')

        mocker.patch.object(Mp4Remux, 'remux', side_effect=remux)

        await wired(RedGifs).download(self.VIDEO_URL)

        assert downloaded == [b'm4v-mp4']

    @pytest.mark.anyio
    async def test_leaves_only_the_remuxed_video_in_the_spool(
        self, video_route, fake_remux, tmp_path
    ):
        target = DownloadTarget(WHATSAPP_VIDEO_MAX_BYTES, tmp_path)

        video = await wired(RedGifs).download(self.VIDEO_URL, target)

        assert list(tmp_path.iterdir()) == [video]

    @pytest.mark.anyio
    async def test_removes_the_download_when_the_remux_fails(self, video_route, mocker, tmp_path):
        mocker.patch.object(Mp4Remux, 'remux', side_effect=VideoRemuxError('Invalid data'))
        target = DownloadTarget(WHATSAPP_VIDEO_MAX_BYTES, tmp_path)
        redgifs = wired(RedGifs)

        with pytest.raises(VideoRemuxError):
            await redgifs.download(self.VIDEO_URL, target)

        assert list(tmp_path.iterdir()) == []

    @pytest.mark.anyio
    async def test_refuses_a_video_over_the_cap(self, video_route, fake_remux, tmp_path):
        target = DownloadTarget(len(b'm4v-mp4') - 1, tmp_path)
        redgifs = wired(RedGifs)

        with pytest.raises(DownloadError) as error:
            await redgifs.download(self.VIDEO_URL, target)

        assert (error.value.user_message, list(tmp_path.iterdir())) == (
            FILE_TOO_LARGE_MESSAGE,
            [],
        )

    @pytest.mark.anyio
    async def test_refuses_a_remux_that_comes_out_over_the_cap(self, video_route, mocker, tmp_path):
        async def remux(_source, target):
            target.write_bytes(b'm4v-mp4-and-more')

        mocker.patch.object(Mp4Remux, 'remux', side_effect=remux)
        target = DownloadTarget(len(b'm4v-mp4'), tmp_path)
        redgifs = wired(RedGifs)

        with pytest.raises(DownloadError) as error:
            await redgifs.download(self.VIDEO_URL, target)

        assert (error.value.user_message, list(tmp_path.iterdir())) == (
            FILE_TOO_LARGE_MESSAGE,
            [],
        )
