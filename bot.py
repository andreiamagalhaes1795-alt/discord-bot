import os
import random

import discord
from discord import app_commands
from discord.ext import commands

import db

TOKEN = os.environ["DISCORD_TOKEN"]

intents = discord.Intents.default()
bot = commands.Bot(command_prefix="!", intents=intents)


@bot.event
async def setup_hook():
    db.init()
    await bot.load_extension("guilda")  # contabilidade-spots, horarios, ausencias, loot, avisos
    await bot.tree.sync()


@bot.event
async def on_ready():
    print(f"Bot online como {bot.user} (ID: {bot.user.id})")
    await bot.change_presence(activity=discord.Game("/ajuda"))


@bot.tree.error
async def on_app_command_error(interaction: discord.Interaction, error: app_commands.AppCommandError):
    if isinstance(error, app_commands.MissingPermissions):
        msg = "Você não tem permissão para usar esse comando."
    else:
        print(f"Erro no comando: {error!r}")
        msg = "Ocorreu um erro ao executar o comando."
    if interaction.response.is_done():
        await interaction.followup.send(msg, ephemeral=True)
    else:
        await interaction.response.send_message(msg, ephemeral=True)


@bot.tree.command(name="ping", description="Mostra a latência do bot")
async def ping(interaction: discord.Interaction):
    await interaction.response.send_message(f"🏓 Pong! {round(bot.latency * 1000)}ms")


@bot.tree.command(name="ola", description="O bot te cumprimenta")
async def ola(interaction: discord.Interaction):
    await interaction.response.send_message(f"Olá, {interaction.user.mention}! 👋")


@bot.tree.command(name="dado", description="Rola um dado")
@app_commands.describe(lados="Número de lados do dado (padrão 6)")
async def dado(interaction: discord.Interaction, lados: app_commands.Range[int, 2, 1000] = 6):
    await interaction.response.send_message(f"🎲 Você tirou **{random.randint(1, lados)}** (d{lados})")


@bot.tree.command(name="userinfo", description="Mostra informações de um usuário")
@app_commands.describe(membro="Usuário (padrão: você)")
async def userinfo(interaction: discord.Interaction, membro: discord.Member | None = None):
    membro = membro or interaction.user
    embed = discord.Embed(title=str(membro), color=discord.Color.blurple())
    embed.set_thumbnail(url=membro.display_avatar.url)
    embed.add_field(name="ID", value=membro.id)
    embed.add_field(name="Conta criada", value=discord.utils.format_dt(membro.created_at, "D"))
    if membro.joined_at:
        embed.add_field(name="Entrou no servidor", value=discord.utils.format_dt(membro.joined_at, "D"))
    await interaction.response.send_message(embed=embed)


@bot.tree.command(name="limpar", description="Apaga mensagens do canal")
@app_commands.describe(quantidade="Quantas mensagens apagar (1-100)")
@app_commands.checks.has_permissions(manage_messages=True)
async def limpar(interaction: discord.Interaction, quantidade: app_commands.Range[int, 1, 100]):
    await interaction.response.defer(ephemeral=True)
    apagadas = await interaction.channel.purge(limit=quantidade)
    await interaction.followup.send(f"🧹 {len(apagadas)} mensagens apagadas.", ephemeral=True)


@bot.tree.command(name="ajuda", description="Lista os comandos")
async def ajuda(interaction: discord.Interaction):
    linhas = []
    for c in bot.tree.get_commands():
        if isinstance(c, app_commands.Group):
            subs = ", ".join(s.name for s in c.commands)
            linhas.append(f"`/{c.name}` — {c.description}\n　↳ {subs}")
        else:
            linhas.append(f"`/{c.name}` — {c.description}")
    await interaction.response.send_message("\n".join(linhas), ephemeral=True)


bot.run(TOKEN)
