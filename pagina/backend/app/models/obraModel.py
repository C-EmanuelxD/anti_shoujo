class Obra:
    Filtros = [
            "Shoujo",
            "Josei",
            "Mahou Shoujo",
            "Age Gap",
            "Bisexual",
            "Boys' Love",
            "Female Harem",
            "Harem",
            "LGBTQ+ Themes",
            "Male Harem",
            "Mixed Gender Harem",
            "Harem",
            "Polyamorous",
            "Yuri",
            "Yaoi"
            ]
    
    def __init__(
            self,
            id: int,
            nome: str | None,
            sinopse: str | None,
            capitulos: int | None,
            nota: int | None,
            link_obra: str | None,
            imagem_capa: str | None,
            tags: list | None,
            generos: list | None,
            pais: str | None = None
            ):
        self.id = id
        self.nome = self._verificador(nome)
        self.sinopse = self._verificador(sinopse)
        self.capitulos = self._verificadorNum(capitulos)
        self.nota = self._verificadorNum(nota)
        self.link_obra = self._verificador(link_obra)
        self.imagem_capa = self._verificador(imagem_capa)
        self.tags = tags if tags is not None else []
        self.generos = generos if generos is not None else []
        self.pais = pais

    def _verificador(self, valor: str | None):
        if valor is None:
            return ""
        else:
            return valor
        
    def _verificadorNum(self, valor: int | None):
        if valor is None:
            return ""
        else:
            return str(valor)
    
    @classmethod
    def transformarDict(cls, dados: dict):
        """Recebe um dicionario e cria a obra a partir dele"""
        return cls(
            id = dados.get('id'),
            nome = dados.get('title', {}).get('romaji'),
            sinopse = dados.get('description'),
            capitulos = dados.get('chapters'),
            nota = dados.get('meanScore'),
            link_obra = dados.get('siteUrl'),
            imagem_capa = dados.get('coverImage', {}).get('medium'),
            tags = dados.get('tags'),
            generos = dados.get('genres'),
            pais = dados.get('countryOfOrigin')
        )
    
    def tagsFiltradas(self) -> list[str]:
        """Tags e generos da obra que estao na lista Filtros."""
        nomes = {tag['name'] for tag in self.tags} | set(self.generos)
        return sorted(nomes & set(self.Filtros))

    def isShoujo(self) -> bool:
        """
        Baseado nos generos e tags, define de acordo com uma lista se
        a obra em questão é shoujo, LGBT ou Harém.
        """
        return bool(self.tagsFiltradas())
    
    def getObra(self):
        """
            Retorna a obra pronta para ser enviada
            ao front-end.
        """
        return {
            'id' : self.id,
            'nome' : self.nome,
            'sinopse' : self.sinopse,
            'capitulos' : self.capitulos,
            'nota' : self.nota,
            'link_obra': self.link_obra,
            'imagem_capa': self.imagem_capa,
            'pais': self.pais,
            'generos': self.generos
        }