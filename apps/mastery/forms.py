from django import forms


class RiotIDForm(forms.Form):
    riot_id = forms.CharField(
        label='Riot ID',
        max_length=128,
        widget=forms.TextInput(attrs={'placeholder': 'GameName#TAG'}),
    )

    def clean_riot_id(self) -> tuple[str, str]:
        raw = self.cleaned_data['riot_id']
        if '#' not in raw:
            raise forms.ValidationError('Riot ID must be in the format GameName#TAG.')
        game_name, _, tag_line = raw.partition('#')
        game_name = game_name.strip()
        tag_line = tag_line.strip()
        if not game_name or not tag_line:
            raise forms.ValidationError('GameName and TAG cannot be empty.')
        return (game_name, tag_line)
