Query = """
    query ($nome: String){
                    Media(type: MANGA, search: $nome, format_not_in: [ONE_SHOT], isAdult: false){
                        id
                        title {
                            romaji
                            english
                        }
                        description
                        chapters
                        meanScore
                        countryOfOrigin
                        siteUrl
                        coverImage {
                            medium
                        }
						genres
						tags {
							name
							rank
						}
                    }
                }
        """