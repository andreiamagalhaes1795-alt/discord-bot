import datetime as dt
from zoneinfo import ZoneInfo

import discord
from discord import app_commands
from discord.ext import commands

import db

TZ = ZoneInfo("America/Sao_Paulo")
DIAS = ["Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado", "Domingo"]
COR = discord.Color.blurple()


# ---------- helpers ----------
def gp(n: int) -> str:
    return f"{n:,}".replace(",", ".") + " gp"


def hoje() -> dt.date:
    return dt.datetime.now(TZ).date()


def parse_data(txt: str) -> dt.date:
    try:
        return dt.datetime.strptime(txt.strip(), "%d/%m/%Y").date()
    except ValueError:
        raise ValueError("Data inválida. Use o formato **DD/MM/AAAA** (ex: 25/12/2026).")


def fmt_data(iso: str) -> str:
    return dt.date.fromisoformat(iso).strftime("%d/%m/%Y")


def ts(criado_em: str) -> int:
    d = dt.datetime.strptime(criado_em, "%Y-%m-%d %H:%M:%S").replace(tzinfo=dt.timezone.utc)
    return int(d.timestamp())


def is_staff(interaction: discord.Interaction) -> bool:
    return interaction.user.guild_permissions.manage_guild


def cortar(texto: str, limite: int = 4000) -> str:
    return texto if len(texto) <= limite else texto[: limite - 3] + "..."


async def remover(interaction: discord.Interaction, tabela: str, item_id: int, so_staff: bool = False):
    """Remove um registro se for do próprio usuário (ou se for staff)."""
    with db.connect() as c:
        row = c.execute(
            f"SELECT user_id FROM {tabela} WHERE id=? AND guild_id=?",
            (item_id, interaction.guild_id),
        ).fetchone()
        if not row:
            msg = f"Não encontrei o registro **#{item_id}**."
        elif not (is_staff(interaction) or (not so_staff and row["user_id"] == interaction.user.id)):
            msg = "Você só pode remover registros seus (ou precisa de permissão de staff)."
        else:
            c.execute(f"DELETE FROM {tabela} WHERE id=?", (item_id,))
            msg = f"🗑️ Registro **#{item_id}** removido."
    await interaction.response.send_message(msg, ephemeral=True)


# ---------- cog ----------
class Guilda(commands.Cog):
    # ===== /contabilidade-spots =====
    contab = app_commands.Group(
        name="contabilidade-spots",
        description="Contabilidade de lucro por spot de caça",
        guild_only=True,
    )

    @contab.command(name="registrar", description="Registra o resultado de uma hunt")
    @app_commands.describe(
        spot="Nome do spot",
        lucro="Lucro em gp (use negativo se deu prejuízo)",
        minutos="Duração da hunt em minutos (opcional)",
    )
    async def contab_registrar(
        self,
        interaction: discord.Interaction,
        spot: app_commands.Range[str, 1, 60],
        lucro: app_commands.Range[int, -(10**12), 10**12],
        minutos: app_commands.Range[int, 1, 1440] | None = None,
    ):
        with db.connect() as c:
            cur = c.execute(
                "INSERT INTO spots (guild_id, user_id, spot, lucro, minutos) VALUES (?,?,?,?,?)",
                (interaction.guild_id, interaction.user.id, spot.strip(), lucro, minutos),
            )
            rid = cur.lastrowid
        extra = f" (~{gp(round(lucro / (minutos / 60)))}/h)" if minutos else ""
        await interaction.response.send_message(
            f"✅ **#{rid}** • {interaction.user.mention} registrou **{spot.strip()}**: {gp(lucro)}{extra}"
        )

    @contab.command(name="resumo", description="Resumo de lucro por spot e por jogador")
    @app_commands.describe(dias="Período em dias (padrão 7)")
    async def contab_resumo(
        self, interaction: discord.Interaction, dias: app_commands.Range[int, 1, 365] = 7
    ):
        periodo = f"-{dias} days"
        with db.connect() as c:
            spots = c.execute(
                """SELECT MIN(spot) AS spot, COUNT(*) AS n, SUM(lucro) AS total,
                          SUM(minutos) AS mins,
                          SUM(CASE WHEN minutos IS NOT NULL THEN lucro END) AS lucro_t
                   FROM spots WHERE guild_id=? AND criado_em >= datetime('now', ?)
                   GROUP BY LOWER(spot) ORDER BY total DESC LIMIT 15""",
                (interaction.guild_id, periodo),
            ).fetchall()
            jogadores = c.execute(
                """SELECT user_id, SUM(lucro) AS total, COUNT(*) AS n FROM spots
                   WHERE guild_id=? AND criado_em >= datetime('now', ?)
                   GROUP BY user_id ORDER BY total DESC LIMIT 5""",
                (interaction.guild_id, periodo),
            ).fetchall()
        if not spots:
            await interaction.response.send_message(
                f"Nenhuma hunt registrada nos últimos {dias} dia(s).", ephemeral=True
            )
            return
        linhas = []
        for s in spots:
            hora = ""
            if s["mins"]:
                hora = f" • ~{gp(round(s['lucro_t'] / (s['mins'] / 60)))}/h"
            linhas.append(
                f"**{s['spot']}** — {s['n']} hunt(s) • {gp(s['total'])} • média {gp(round(s['total'] / s['n']))}{hora}"
            )
        total = sum(s["total"] for s in spots)
        embed = discord.Embed(
            title=f"📊 Contabilidade — últimos {dias} dia(s)",
            description=cortar("\n".join(linhas)),
            color=COR,
        )
        embed.add_field(
            name="🏆 Top jogadores",
            value="\n".join(
                f"{i}. <@{j['user_id']}> — {gp(j['total'])} ({j['n']} hunts)"
                for i, j in enumerate(jogadores, 1)
            ),
            inline=False,
        )
        embed.set_footer(text=f"Total geral: {gp(total)}")
        await interaction.response.send_message(embed=embed)

    @contab.command(name="listar", description="Mostra as últimas hunts registradas")
    @app_commands.describe(limite="Quantidade (padrão 10)")
    async def contab_listar(
        self, interaction: discord.Interaction, limite: app_commands.Range[int, 1, 25] = 10
    ):
        with db.connect() as c:
            rows = c.execute(
                "SELECT * FROM spots WHERE guild_id=? ORDER BY id DESC LIMIT ?",
                (interaction.guild_id, limite),
            ).fetchall()
        if not rows:
            await interaction.response.send_message("Nada registrado ainda.", ephemeral=True)
            return
        linhas = [
            f"`#{r['id']}` **{r['spot']}** — {gp(r['lucro'])} • <@{r['user_id']}> • <t:{ts(r['criado_em'])}:d>"
            for r in rows
        ]
        await interaction.response.send_message(
            embed=discord.Embed(title="🧾 Últimas hunts", description=cortar("\n".join(linhas)), color=COR)
        )

    @contab.command(name="remover", description="Remove um registro (seu, ou qualquer um se for staff)")
    @app_commands.describe(id="Número do registro (veja em /contabilidade-spots listar)")
    async def contab_remover(self, interaction: discord.Interaction, id: int):
        await remover(interaction, "spots", id)

    # ===== /horarios =====
    horarios = app_commands.Group(
        name="horarios", description="Horários de eventos e atividades", guild_only=True
    )

    @horarios.command(name="adicionar", description="Adiciona um horário (staff)")
    @app_commands.describe(evento="Nome do evento", dia="Dia da semana", hora="Hora no formato HH:MM")
    @app_commands.choices(dia=[app_commands.Choice(name=n, value=i) for i, n in enumerate(DIAS)])
    @app_commands.checks.has_permissions(manage_guild=True)
    async def horarios_adicionar(
        self,
        interaction: discord.Interaction,
        evento: app_commands.Range[str, 1, 80],
        dia: app_commands.Choice[int],
        hora: str,
    ):
        try:
            h = dt.datetime.strptime(hora.strip(), "%H:%M")
        except ValueError:
            await interaction.response.send_message("Hora inválida. Use **HH:MM** (ex: 20:30).", ephemeral=True)
            return
        with db.connect() as c:
            cur = c.execute(
                "INSERT INTO horarios (guild_id, user_id, evento, dia, hora) VALUES (?,?,?,?,?)",
                (interaction.guild_id, interaction.user.id, evento.strip(), dia.value, f"{h:%H:%M}"),
            )
            rid = cur.lastrowid
        await interaction.response.send_message(
            f"🕒 **#{rid}** — {evento.strip()} toda **{dia.name}** às **{h:%H:%M}** (horário de Brasília)."
        )

    @horarios.command(name="listar", description="Mostra a agenda semanal")
    async def horarios_listar(self, interaction: discord.Interaction):
        with db.connect() as c:
            rows = c.execute(
                "SELECT * FROM horarios WHERE guild_id=? ORDER BY dia, hora", (interaction.guild_id,)
            ).fetchall()
        if not rows:
            await interaction.response.send_message("Nenhum horário cadastrado.", ephemeral=True)
            return
        embed = discord.Embed(title="🗓️ Agenda semanal", color=COR)
        for i, nome in enumerate(DIAS):
            doia = [r for r in rows if r["dia"] == i]
            if doia:
                embed.add_field(
                    name=nome,
                    value="\n".join(f"`{r['hora']}` {r['evento']} (#{r['id']})" for r in doia),
                    inline=False,
                )
        embed.set_footer(text="Horário de Brasília")
        await interaction.response.send_message(embed=embed)

    @horarios.command(name="remover", description="Remove um horário (staff)")
    @app_commands.describe(id="Número do horário (veja em /horarios listar)")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def horarios_remover(self, interaction: discord.Interaction, id: int):
        await remover(interaction, "horarios", id, so_staff=True)

    # ===== /ausencias =====
    ausencias = app_commands.Group(
        name="ausencias", description="Avise quando você não vai poder jogar", guild_only=True
    )

    @ausencias.command(name="registrar", description="Registra uma ausência")
    @app_commands.describe(
        inicio="Primeiro dia (DD/MM/AAAA)",
        fim="Último dia (DD/MM/AAAA)",
        motivo="Motivo (opcional)",
    )
    async def ausencias_registrar(
        self,
        interaction: discord.Interaction,
        inicio: str,
        fim: str,
        motivo: app_commands.Range[str, 1, 200] | None = None,
    ):
        try:
            d1, d2 = parse_data(inicio), parse_data(fim)
        except ValueError as e:
            await interaction.response.send_message(str(e), ephemeral=True)
            return
        if d2 < d1:
            await interaction.response.send_message("A data final não pode ser antes da inicial.", ephemeral=True)
            return
        if d2 < hoje():
            await interaction.response.send_message("Essa ausência já passou.", ephemeral=True)
            return
        with db.connect() as c:
            cur = c.execute(
                "INSERT INTO ausencias (guild_id, user_id, inicio, fim, motivo) VALUES (?,?,?,?,?)",
                (interaction.guild_id, interaction.user.id, d1.isoformat(), d2.isoformat(), motivo),
            )
            rid = cur.lastrowid
        extra = f"\nMotivo: {motivo}" if motivo else ""
        await interaction.response.send_message(
            f"🏖️ **#{rid}** • {interaction.user.mention} ausente de **{d1:%d/%m/%Y}** até **{d2:%d/%m/%Y}**.{extra}"
        )

    @ausencias.command(name="listar", description="Mostra ausências atuais e futuras")
    async def ausencias_listar(self, interaction: discord.Interaction):
        h = hoje()
        with db.connect() as c:
            rows = c.execute(
                "SELECT * FROM ausencias WHERE guild_id=? AND fim >= ? ORDER BY inicio",
                (interaction.guild_id, h.isoformat()),
            ).fetchall()
        if not rows:
            await interaction.response.send_message("Ninguém ausente no momento 🎉", ephemeral=True)
            return
        linhas = []
        for r in rows:
            agora = "🔴 " if r["inicio"] <= h.isoformat() else "🟡 "
            motivo = f" — {r['motivo']}" if r["motivo"] else ""
            linhas.append(
                f"{agora}`#{r['id']}` <@{r['user_id']}>: {fmt_data(r['inicio'])} → {fmt_data(r['fim'])}{motivo}"
            )
        embed = discord.Embed(title="📅 Ausências", description=cortar("\n".join(linhas)), color=COR)
        embed.set_footer(text="🔴 ausente agora • 🟡 ausência futura")
        await interaction.response.send_message(embed=embed)

    @ausencias.command(name="cancelar", description="Cancela uma ausência (sua, ou qualquer uma se for staff)")
    @app_commands.describe(id="Número da ausência (veja em /ausencias listar)")
    async def ausencias_cancelar(self, interaction: discord.Interaction, id: int):
        await remover(interaction, "ausencias", id)

    # ===== /loot =====
    loot = app_commands.Group(name="loot", description="Registro de loots e drops", guild_only=True)

    @loot.command(name="registrar", description="Registra um item dropado")
    @app_commands.describe(
        item="Nome do item",
        quantidade="Quantidade (padrão 1)",
        valor="Valor total estimado em gp (opcional)",
        origem="De onde veio: boss, spot... (opcional)",
    )
    async def loot_registrar(
        self,
        interaction: discord.Interaction,
        item: app_commands.Range[str, 1, 80],
        quantidade: app_commands.Range[int, 1, 100000] = 1,
        valor: app_commands.Range[int, 0, 10**12] | None = None,
        origem: app_commands.Range[str, 1, 60] | None = None,
    ):
        with db.connect() as c:
            cur = c.execute(
                "INSERT INTO loot (guild_id, user_id, item, qtd, valor, origem) VALUES (?,?,?,?,?,?)",
                (interaction.guild_id, interaction.user.id, item.strip(), quantidade, valor, origem),
            )
            rid = cur.lastrowid
        partes = [f"💎 **#{rid}** • {interaction.user.mention} dropou **{quantidade}x {item.strip()}**"]
        if valor is not None:
            partes.append(f"valor {gp(valor)}")
        if origem:
            partes.append(f"origem: {origem}")
        await interaction.response.send_message(" • ".join(partes))

    @loot.command(name="listar", description="Mostra os últimos loots")
    @app_commands.describe(limite="Quantidade (padrão 10)", jogador="Filtrar por jogador (opcional)")
    async def loot_listar(
        self,
        interaction: discord.Interaction,
        limite: app_commands.Range[int, 1, 25] = 10,
        jogador: discord.Member | None = None,
    ):
        sql = "SELECT * FROM loot WHERE guild_id=?"
        args: list = [interaction.guild_id]
        if jogador:
            sql += " AND user_id=?"
            args.append(jogador.id)
        sql += " ORDER BY id DESC LIMIT ?"
        args.append(limite)
        with db.connect() as c:
            rows = c.execute(sql, args).fetchall()
        if not rows:
            await interaction.response.send_message("Nenhum loot registrado.", ephemeral=True)
            return
        linhas = []
        for r in rows:
            txt = f"`#{r['id']}` **{r['qtd']}x {r['item']}**"
            if r["valor"] is not None:
                txt += f" — {gp(r['valor'])}"
            if r["origem"]:
                txt += f" • {r['origem']}"
            txt += f" • <@{r['user_id']}> • <t:{ts(r['criado_em'])}:d>"
            linhas.append(txt)
        await interaction.response.send_message(
            embed=discord.Embed(title="💎 Últimos loots", description=cortar("\n".join(linhas)), color=COR)
        )

    @loot.command(name="remover", description="Remove um loot (seu, ou qualquer um se for staff)")
    @app_commands.describe(id="Número do loot (veja em /loot listar)")
    async def loot_remover(self, interaction: discord.Interaction, id: int):
        await remover(interaction, "loot", id)

    # ===== /avisos =====
    avisos = app_commands.Group(name="avisos", description="Avisos e comunicados", guild_only=True)

    @avisos.command(name="publicar", description="Publica um aviso em um canal (staff)")
    @app_commands.describe(
        titulo="Título do aviso",
        mensagem="Texto do aviso (use \\n para quebrar linha)",
        canal="Canal de destino (padrão: o canal atual)",
        mencionar="Cargo a ser mencionado (opcional)",
    )
    @app_commands.checks.has_permissions(manage_guild=True)
    async def avisos_publicar(
        self,
        interaction: discord.Interaction,
        titulo: app_commands.Range[str, 1, 200],
        mensagem: app_commands.Range[str, 1, 3500],
        canal: discord.TextChannel | None = None,
        mencionar: discord.Role | None = None,
    ):
        canal = canal or interaction.channel
        texto = mensagem.replace("\\n", "\n")
        embed = discord.Embed(title=f"📢 {titulo}", description=texto, color=discord.Color.orange())
        embed.set_footer(text=f"Aviso de {interaction.user.display_name}")
        embed.timestamp = dt.datetime.now(dt.timezone.utc)
        try:
            await canal.send(
                content=mencionar.mention if mencionar else None,
                embed=embed,
                allowed_mentions=discord.AllowedMentions(roles=[mencionar]) if mencionar else discord.AllowedMentions.none(),
            )
        except discord.Forbidden:
            await interaction.response.send_message(
                f"Não tenho permissão para enviar mensagens em {canal.mention}.", ephemeral=True
            )
            return
        with db.connect() as c:
            c.execute(
                "INSERT INTO avisos (guild_id, user_id, canal_id, titulo, mensagem) VALUES (?,?,?,?,?)",
                (interaction.guild_id, interaction.user.id, canal.id, titulo, texto),
            )
        await interaction.response.send_message(f"✅ Aviso publicado em {canal.mention}.", ephemeral=True)

    @avisos.command(name="listar", description="Mostra os últimos avisos publicados")
    @app_commands.describe(limite="Quantidade (padrão 5)")
    async def avisos_listar(
        self, interaction: discord.Interaction, limite: app_commands.Range[int, 1, 15] = 5
    ):
        with db.connect() as c:
            rows = c.execute(
                "SELECT * FROM avisos WHERE guild_id=? ORDER BY id DESC LIMIT ?",
                (interaction.guild_id, limite),
            ).fetchall()
        if not rows:
            await interaction.response.send_message("Nenhum aviso publicado ainda.", ephemeral=True)
            return
        embed = discord.Embed(title="📢 Últimos avisos", color=discord.Color.orange())
        for r in rows:
            embed.add_field(
                name=f"{r['titulo']} — <t:{ts(r['criado_em'])}:d>",
                value=cortar(r["mensagem"], 300) + f"\n— <@{r['user_id']}> em <#{r['canal_id']}>",
                inline=False,
            )
        await interaction.response.send_message(embed=embed)


async def setup(bot: commands.Bot):
    await bot.add_cog(Guilda())
