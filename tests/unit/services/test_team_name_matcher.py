import pytest

from bot.domain.services.football.team_name_matcher import TeamNameMatcher


class TestBest:
    def test_picks_the_closest_name(self):
        assert TeamNameMatcher.best('Fluminense', ['Palmeiras', 'Fluminense']) == 'Fluminense'

    def test_returns_none_without_a_good_match(self):
        assert TeamNameMatcher.best('Fluminense', ['Completely Different FC']) is None

    def test_returns_none_without_candidates(self):
        assert TeamNameMatcher.best('Flamengo', []) is None

    @pytest.mark.parametrize(('name', 'candidate'), [('Grêmio', 'Gremio'), ('Gremio', 'Grêmio')])
    def test_ignores_accents(self, name, candidate):
        assert TeamNameMatcher.best(name, ['Palmeiras', candidate]) == candidate


class TestPair:
    @pytest.mark.parametrize(
        ('official', 'short'),
        [
            ('Società Sportiva Lazio S.p.A.', 'Lazio'),
            ('Grêmio Foot-Ball Porto Alegrense', 'Grêmio'),
            ('Instituto Atlético Central Córdoba', 'Instituto (Córdoba)'),
            ('Racing Club Asociación Civil de Avellaneda', 'Racing Club'),
            ('Sociedade Esportiva Palmeiras', 'Palmeiras'),
        ],
    )
    def test_official_names_contain_the_short_ones(self, official, short):
        assert TeamNameMatcher.pair([official], ['Flamengo', short]) == {official: short}

    def test_each_candidate_is_used_once(self):
        pairs = TeamNameMatcher.pair(
            ['West Ham United', 'Leeds United', 'Inter Milan', 'AC Milan'],
            ['Leeds United', 'AC Milan', 'Internazionale'],
        )

        assert pairs == {
            'Leeds United': 'Leeds United',
            'AC Milan': 'AC Milan',
            'Inter Milan': 'Internazionale',
        }

    def test_pairs_both_atleticos_when_both_clubs_are_in_the_table(self):
        pairs = TeamNameMatcher.pair(
            ['Clube Atlético Mineiro', 'Atlético Clube Goianiense'],
            ['Atlético-GO', 'Atlético-MG'],
        )

        assert pairs == {
            'Clube Atlético Mineiro': 'Atlético-MG',
            'Atlético Clube Goianiense': 'Atlético-GO',
        }


class TestExactTies:
    @pytest.mark.parametrize(
        'candidates', [['Atlético-GO', 'Atlético-MG'], ['Atlético-MG', 'Atlético-GO']]
    )
    def test_skips_a_name_tied_between_two_candidates(self, candidates):
        assert TeamNameMatcher.pair(['Clube Atlético Mineiro'], candidates) == {}

    def test_a_tied_name_does_not_fall_back_to_a_weaker_candidate(self):
        pairs = TeamNameMatcher.pair(
            ['Clube Atlético Mineiro'],
            ['Atlético-GO', 'Atlético-MG', 'Atlético Bucaramanga'],
        )

        assert pairs == {}

    def test_a_tied_candidate_is_not_given_to_a_weaker_name(self):
        pairs = TeamNameMatcher.pair(
            ['Clube Atlético Mineiro', 'América Futebol Clube (MG)'],
            ['Atlético-GO', 'Atlético-MG'],
        )

        assert pairs == {}

    @pytest.mark.parametrize(
        'names', [['Atlético-GO', 'Atlético-MG'], ['Atlético-MG', 'Atlético-GO']]
    )
    def test_skips_a_candidate_tied_between_two_names(self, names):
        assert TeamNameMatcher.pair(names, ['Clube Atlético Mineiro']) == {}

    def test_a_tied_candidate_does_not_fall_back_to_a_weaker_name(self):
        pairs = TeamNameMatcher.pair(
            ['Atlético-GO', 'Atlético-MG', 'Atlético Clube Goianiense'],
            ['Clube Atlético Mineiro'],
        )

        assert pairs == {}
